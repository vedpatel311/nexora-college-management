"""Isolated student profile, enrollment, privacy and legacy-compatibility workflows."""
from datetime import date,datetime,timedelta
import csv
import io
import pytest
from sqlalchemy import select,func,update
from sqlalchemy.exc import IntegrityError
from test_workflows import client,login
from test_phase2a import submit,approve,raw_token,setup
from app.models import (User,Student,Programme,Subject,FacultyAssignment,Admission,Enrollment,
                        StudentHistory,EmailOutbox,utcnow)

BASE='/api/admin/students/1'
REASON='Synthetic reviewed correction'


def admin_profile(client):
    headers=login(client,'admin')
    return headers,client.get(BASE).json()


def update_profile(client,headers,version=1,**values):
    return client.post(BASE+'/profile',headers=headers,json={'expected_version':version,'reason':REASON,**values})


def another(client,semester=2,**kwargs):
    with client.factory() as db:
        user=User(name='Synthetic Second Student',email='second@example.com',role='student',password_hash='unused synthetic hash')
        db.add(user);db.flush()
        row=Student(user_id=user.id,programme_id=1,enrollment_no='SECOND001',semester=semester,**kwargs)
        db.add(row);db.commit();return row.id


@pytest.mark.parametrize('path',['/api/admin/students','/api/admin/students/1','/api/admin/students/statistics','/api/admin/students/export','/api/faculty/students','/api/student/profile'])
def test_protected_reads(client,path):
    assert client.get(path).status_code==401


def test_admin_profile_contact_and_audit_without_private_values(client):
    headers,initial=admin_profile(client)
    assert initial['enrollment_no']=='TEST001' and initial['account_status']=='ACTIVE'
    assert initial['first_name'] is None and initial['profile_completeness']==0
    response=update_profile(client,headers,first_name='Synthetic',middle_name='A',last_name='Student',phone='9999999999',address='PRIVATE STREET',city='Bharuch',state='Gujarat',postal_code='392001')
    assert response.status_code==200,response.text
    data=response.json()
    assert data['name']=='Synthetic A Student' and data['version']==2
    assert data['profile_completeness']==100 and data['phone']=='+919999999999'
    assert data['enrollment_no']==initial['enrollment_no']
    history=client.get(BASE+'/history').json()
    assert history['total']==1 and 'address' in history['items'][0]['changed_fields']
    assert 'PRIVATE STREET' not in str(history)
    with client.factory() as db:
        assert db.get(User,3).name=='Synthetic A Student'
        assert db.get(Student,1).updated_by==1


@pytest.mark.parametrize('values',[{'role':'admin'},{'user_id':1},{'enrollment_no':'HACK'},{'email':'new@example.com'},{'document_status':'verified'},{'name':None},{'date_of_birth':'2999-01-01'}])
def test_admin_mass_assignment_and_validation(client,values):
    headers,_=admin_profile(client)
    # Optional name cannot clear the required account display name; explicit null
    # is a no-op, other protected fields and future DOB are rejected.
    response=update_profile(client,headers,**values)
    if values=={'name':None}:
        assert response.status_code==200 and response.json()['name']=='student'
    else:assert response.status_code==422
    assert client.get(BASE).json()['enrollment_no']=='TEST001'


def test_stale_edit_cannot_overwrite_contact(client):
    headers,_=admin_profile(client)
    assert update_profile(client,headers,phone='9999999999').status_code==200
    assert update_profile(client,headers,address='stale overwrite').status_code==409
    data=client.get(BASE).json();assert data['address'] is None and data['phone']=='+919999999999'


def test_student_self_service_and_cross_account_restrictions(client):
    other=another(client)
    headers=login(client,'student')
    data=client.get('/api/student/profile?student_id='+str(other)).json()
    assert data['id']==1 and data['enrollment_no']=='TEST001'
    assert client.get('/api/admin/students').status_code==403
    assert client.get(f'/api/faculty/students/{other}').status_code==403
    endpoint='/api/student/profile/contact'
    assert client.post(endpoint,json={'expected_version':1,'phone':'9999999999'}).status_code==403
    assert client.post(endpoint,headers=headers,json={'expected_version':1,'phone':'9999999999'}).status_code==200
    for field,value in [('student_id',other),('semester',2),('programme_id',1),('enrollment_no','HACK'),('role','admin'),('document_status','verified'),('email','attacker@example.com')]:
        assert client.post(endpoint,headers=headers,json={'expected_version':2,field:value}).status_code==422
    with client.factory() as db:assert db.get(Student,other).phone is None


@pytest.mark.parametrize('role',['faculty','student'])
def test_non_admin_cannot_change_student_records(client,role):
    headers=login(client,role)
    for section in ('profile','enrollment','status','documents','reconcile'):
        assert client.post(BASE+'/'+section,headers=headers,json={'expected_version':1,'reason':REASON,'status':'verified','confirm':True}).status_code==403
    assert client.get('/api/admin/students/export').status_code==403
    assert client.get(BASE+'/history').status_code==403


def test_semester_roll_constraints_course_correction_and_history(client):
    other=another(client,semester=1)
    headers,_=admin_profile(client)
    endpoint=BASE+'/enrollment'
    for fields in ({'semester':0},{'semester':5},{'programme_id':99999},{'programme_id':None},{'academic_year':'2026-2028'},{'roll_number':'01'}):
        assert client.post(endpoint,headers=headers,json={'expected_version':1,'reason':REASON,**fields}).status_code==422
    body={'expected_version':1,'reason':REASON,'academic_year':'2026-2027','batch':'2026','roll_number':'01','section':'A'}
    assert client.post(endpoint,headers=headers,json=body).status_code==200
    assert client.post(f'/api/admin/students/{other}/enrollment',headers=headers,json=body).status_code==409
    body['section']='B'
    assert client.post(f'/api/admin/students/{other}/enrollment',headers=headers,json=body).status_code==200
    with client.factory() as db:
        programme=Programme(code='ALT',name='Alternate programme',semesters=2);db.add(programme);db.commit();programme_id=programme.id
    assert client.post(endpoint,headers=headers,json={'expected_version':2,'reason':REASON,'programme_id':programme_id,'semester':2}).status_code==200
    assert client.get(BASE).json()['enrollment_no']=='TEST001'
    assert client.get(BASE+'/history').json()['total']==2


def test_document_verification_and_lifecycle_preserve_account(client):
    headers,_=admin_profile(client)
    assert client.post(BASE+'/documents',headers=headers,json={'expected_version':1,'reason':REASON,'status':'verified'}).status_code==200
    data=client.get(BASE).json();assert data['documents_verified_by']==1 and data['documents_verified_at']
    version=2
    for state in ('on_hold','active','graduated'):
        response=client.post(BASE+'/status',headers=headers,json={'expected_version':version,'reason':REASON,'status':state,'confirm':True})
        assert response.status_code==200,response.text
        version+=1
    assert client.post(BASE+'/status',headers=headers,json={'expected_version':version,'reason':REASON,'status':'active','confirm':True}).status_code==409
    assert client.post(BASE+'/status',headers=headers,json={'expected_version':version,'reason':REASON,'status':'active','confirm':False}).status_code==422
    login(client,'student')
    assert client.get('/api/student/profile').json()['enrollment_status']=='graduated'
    with client.factory() as db:
        assert db.get(User,3).active
        assert db.scalar(select(func.count()).select_from(StudentHistory))==4


def test_listing_search_filters_sorting_stats_and_query_safety(client):
    another(client,batch='2025',enrollment_status='on_hold')
    headers,_=admin_profile(client)
    response=client.get('/api/admin/students?per_page=1&page=2&sort=name&direction=desc')
    assert response.status_code==200 and response.json()['total']==2 and len(response.json()['items'])==1
    for query in ('q=SECOND001','q=second%40example.com','semester=2','batch=2025','status=on_hold'):
        result=client.get('/api/admin/students?'+query).json();assert result['total']==1
    assert client.get('/api/admin/students?q=%25').json()['total']==0
    assert client.get('/api/admin/students?q=%27%20OR%201%3D1--').json()['total']==0
    assert client.get('/api/admin/students?per_page=101').status_code==422
    assert client.get('/api/admin/students?sort=password_hash').status_code==422
    stats=client.get('/api/admin/students/statistics').json()
    assert stats['total']==2 and stats['active']==1 and stats['pending_documents']==2
    assert 'password' not in str(response.json())


def test_faculty_directory_uses_assignments_and_minimizes_data(client):
    other=another(client)
    headers=login(client,'faculty')
    rows=client.get('/api/faculty/students').json()
    assert rows['total']==1 and rows['items'][0]['id']==1
    assert client.get('/api/faculty/students/1').status_code==200
    assert client.get(f'/api/faculty/students/{other}').status_code==404
    for key in ('email','phone','address','date_of_birth','gender','document_status','account_status','user_id'):
        assert key not in rows['items'][0]
    assert client.get('/api/faculty/students?q=second%40example.com').json()['total']==0
    with client.factory() as db:
        assignment=db.scalar(select(FacultyAssignment));db.delete(assignment);db.commit()
    assert client.get('/api/faculty/students').json()['total']==0


def test_csv_export_formula_protection_and_audit(client):
    with client.factory() as db:db.get(User,3).name='  =SYNTHETIC()';db.commit()
    headers=login(client,'admin')
    response=client.get('/api/admin/students/export')
    assert response.status_code==200 and 'no-store' in response.headers['cache-control']
    assert list(csv.reader(io.StringIO(response.text)))[1][1].startswith("'")
    assert 'emergency' not in response.text and 'password_hash' not in response.text
    with client.factory() as db:
        entry=db.scalar(select(StudentHistory));assert entry.action=='csv_export' and entry.student_id is None
    for _ in range(4):assert client.get('/api/admin/students/export').status_code==200
    assert client.get('/api/admin/students/export').status_code==429


def test_admission_approval_initializes_profile_once_and_preserves_mail(client):
    submit(client);headers,admission_id,number=approve(client)
    row=next(r for r in client.get('/api/admin/students').json()['items'] if r['enrollment_no']==number)
    data=client.get('/api/admin/students/'+str(row['id'])).json()
    assert data['phone']=='+919876543210' and data['batch']=='2026'
    assert data['admission']['id']==admission_id and data['first_name'] is None
    assert client.post(f'/api/admin/admissions/{admission_id}/review',headers=headers,json={'decision':'approved'}).json()['already_processed']
    assert setup(client,raw_token(client,'admission_approved')).status_code==200
    assert client.post('/api/auth/login',json={'username':number,'password':'Synthetic-password-123'}).status_code==200
    assert client.get('/api/student/profile').json()['enrollment_no']==number
    with client.factory() as db:
        assert db.scalar(select(func.count()).select_from(Enrollment))==1
        assert db.scalar(select(func.count()).select_from(EmailOutbox))==3
        assert db.scalar(select(func.count()).select_from(StudentHistory))==1


def test_legacy_link_and_reconcile_are_explicit_idempotent_and_do_not_send_mail(client):
    original=utcnow()-timedelta(days=30)
    with client.factory() as db:
        admission=Admission(reference='LEGACY-SYNTHETIC',name='student',email='student@nexora.test',phone='+919999999999',programme_id=1,cycle_id=1,status='approved',reviewed_at=original,enrolled_at=original)
        db.add(admission);db.commit();key=admission.id
    headers=login(client,'admin')
    body={'expected_version':1,'reason':REASON}
    endpoint=f'/api/admin/admissions/{key}/reconcile-student'
    assert client.post(endpoint,headers=headers,json=body).json()['student_id']==1
    assert client.post(endpoint,headers=headers,json=body).json()['already_linked']
    data=client.post(BASE+'/reconcile',headers=headers,json={**body,'expected_version':2}).json()
    assert data['phone']=='+919999999999' and data['admission_date']==str(original.date())
    assert client.post(BASE+'/reconcile',headers=headers,json={**body,'expected_version':3}).json()['version']==3
    with client.factory() as db:
        assert db.get(Admission,key).reviewed_at==original
        assert db.get(Student,1).enrollment_no=='TEST001'
        assert db.scalar(select(func.count()).select_from(Enrollment))==1
        assert db.scalar(select(func.count()).select_from(User))==3
        assert db.scalar(select(func.count()).select_from(EmailOutbox))==0
        assert db.scalar(select(func.count()).select_from(StudentHistory))==2


def test_student_identifiers_unique_and_audit_immutable(client):
    headers,_=admin_profile(client)
    update_profile(client,headers,phone='9999999999')
    with client.factory() as db:
        with pytest.raises(RuntimeError):db.execute(update(StudentHistory).values(reason='tampered'))
        db.rollback()
        history=db.scalar(select(StudentHistory));history.reason='tampered'
        with pytest.raises(RuntimeError):db.commit()
        db.rollback()
    for user_id,enrollment_no in ((3,'DIFFERENT'),(1,'TEST001')):
        with client.factory() as db:
            db.add(Student(user_id=user_id,programme_id=1,enrollment_no=enrollment_no,semester=1))
            with pytest.raises(IntegrityError):db.commit()
            db.rollback()


def test_identifier_generation_skips_existing_values_without_regenerating_them(client):
    from app.admission_service import student_identifier
    from app.models import AdmissionCycle
    with client.factory() as db:
        row=db.get(Student,1);row.enrollment_no='NEX20260001';db.commit()
        cycle=db.get(AdmissionCycle,1)
        assert student_identifier(db,cycle)=='NEX20260002'
        assert student_identifier(db,cycle)=='NEX20260003'
        db.commit();assert db.get(Student,1).enrollment_no=='NEX20260001'


def test_export_limit_requires_narrower_filters(client):
    with client.factory.begin() as db:
        for n in range(1000):
            user=User(name='Synthetic Export Row',email=f'export-{n}@example.com',role='student',password_hash='SYNTHETIC_UNUSED_HASH')
            db.add(user);db.flush();db.add(Student(user_id=user.id,programme_id=1,enrollment_no=f'SYN-EXPORT-{n}',semester=1))
    login(client,'admin')
    assert client.get('/api/admin/students/export').status_code==422
    assert client.get('/api/admin/students/export?q=TEST001').status_code==200


def test_legacy_reconciliation_rejects_missing_accounts_and_never_creates_passwords(client):
    with client.factory.begin() as db:
        db.add(Admission(reference='LEGACY-NO-ACCOUNT',name='Synthetic missing account',email='missing@example.com',phone='+919999999999',programme_id=1,cycle_id=1,status='approved'))
    headers=login(client,'admin')
    candidates=client.get('/api/admin/student-reconciliation').json()
    assert candidates['total']==1 and not candidates['items'][0]['can_link']
    response=client.post('/api/admin/admissions/1/reconcile-student',headers=headers,json={'expected_version':1,'reason':REASON})
    assert response.status_code==409
    with client.factory() as db:
        assert db.scalar(select(func.count()).select_from(User))==3
        assert db.scalar(select(func.count()).select_from(EmailOutbox))==0


def test_contact_updates_are_rate_limited(client):
    headers=login(client,'student')
    for _ in range(30):assert client.post('/api/student/profile/contact',headers=headers,json={'expected_version':1}).status_code==200
    assert client.post('/api/student/profile/contact',headers=headers,json={'expected_version':1}).status_code==429
