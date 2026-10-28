import os
os.environ['DATABASE_URL'] = 'sqlite://'
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from app.database import Base, get_db
from app.main import app, passwords
from app.models import User, Programme, Subject, Student, FacultyAssignment, Admission, Session, PublicCourse

@pytest.fixture()
def client(tmp_path,monkeypatch):
    from cryptography.fernet import Fernet
    monkeypatch.setenv('MAIL_ENCRYPTION_KEY',Fernet.generate_key().decode())
    monkeypatch.setenv('EMAIL_MODE','capture')
    monkeypatch.setenv('EMAIL_ENABLED','false')
    monkeypatch.setenv('EMAIL_CAPTURE_DIR',str(tmp_path/'capture'))
    engine = create_engine('sqlite://', connect_args={'check_same_thread': False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine)
    with factory() as db:
        from app.models import AdmissionCycle
        db.add(AdmissionCycle(code='2026',name='Test Admissions',active=True))
        programme = Programme(code='TEST', name='Test Programme', semesters=4)
        db.add(programme)
        db.flush()
        for role in ('admin','faculty','student'):
            user = User(name=role, email=f'{role}@nexora.test', role=role, password_hash=passwords.hash('Test-password-123'))
            db.add(user)
            db.flush()
            if role == 'student':
                db.add(Student(user_id=user.id, programme_id=programme.id, enrollment_no='TEST001', semester=1))
        db.add(Subject(programme_id=programme.id, code='T101', name='Test subject', semester=1))
        db.flush()
        db.add(FacultyAssignment(faculty_id=2, subject_id=1))
        import json
        from pathlib import Path
        content=json.loads(Path('migrations/data/0007_course_content.json').read_text())
        names={'bca':('BCA','Bachelor of Computer Applications'),'mca':('MCA','Master of Computer Applications'),'bsc-it':('B.Sc. IT','Bachelor of Science in Information Technology'),'msc-it':('M.Sc. IT','Master of Science in Information Technology')}
        for slug,values in content.items():
            overview=values.pop('overview')
            code,name=names[slug]
            db.add(PublicCourse(slug=slug,code=code,name=name,description=overview,**values))
        db.commit()
    def override():
        with factory() as db:
            yield db
    app.dependency_overrides[get_db] = override
    with TestClient(app) as c:
        c.factory = factory
        yield c
    app.dependency_overrides.clear()
    engine.dispose()

def login(client, role):
    response = client.post('/api/auth/login', json={'email':f'{role}@nexora.test','password':'Test-password-123'})
    assert response.status_code == 200
    assert 'HttpOnly' in response.headers['set-cookie']
    return {'X-CSRF-Token':response.json()['csrf_token']}

@pytest.mark.parametrize('role', ['admin','faculty','student'])
def test_roles_sessions_and_logout(client, role):
    assert client.get('/api/health').json() == {'status':'ok'}
    assert client.get('/api/auth/me').status_code == 401
    headers = login(client, role)
    assert client.get('/api/auth/me').json()['role'] == role
    for target in ('admin','faculty','student'):
        assert client.get(f'/api/dashboard/{target}').status_code == (200 if target == role else 403)
    assert client.post('/api/auth/logout').status_code == 403
    assert client.post('/api/auth/logout', headers=headers).status_code == 200
    assert client.get('/api/auth/me').status_code == 401

application = {'name':'Applicant Example','email':'applicant@example.com','phone':'+91 9999999999','programme_id':1}

def apply(client):
    response = client.post('/api/admissions', json=application)
    assert response.status_code == 201
    assert 'email' not in response.json()

def activation_raw(client):
    from app.models import EmailOutbox
    from app.mail_service import payload
    from urllib.parse import urlsplit,parse_qs
    with client.factory() as db:
        row=db.scalar(select(EmailOutbox).where(EmailOutbox.template=='admission_approved').order_by(EmailOutbox.id.desc()))
        text=payload(row)['text']
    link=next(line for line in text.splitlines() if '/activate#token=' in line)
    return parse_qs(urlsplit(link).fragment)['token'][0]

def test_admission_to_enrollment(client):
    apply(client)
    assert client.post('/api/admissions',json=application).json()['replayed']
    assert client.get('/api/admin/admissions').status_code==401
    headers=login(client,'admin')
    url='/api/admin/admissions/1'
    assert client.post(url+'/review',json={'decision':'approved'}).status_code==403
    response=client.post(url+'/review',headers=headers,json={'decision':'approved','note':'Documents verified'})
    assert response.status_code==200
    number=response.json()['student_id']
    assert number.startswith('NEX2026')
    assert client.post(url+'/review',headers=headers,json={'decision':'approved'}).json()['already_processed']
    assert client.post(url+'/enroll',headers=headers,json={'password':'Ignored-password-123'}).status_code==409
    assert client.post('/api/auth/login',json={'email':application['email'],'password':'New-student-password-123'}).status_code==401
    raw=activation_raw(client)
    assert client.post('/api/auth/activate',json={'token':raw,'password':'New-student-password-123','confirm_password':'New-student-password-123'}).status_code==200
    assert client.post('/api/auth/login',json={'username':number,'password':'New-student-password-123'}).status_code==200
    assert client.get('/api/dashboard/student').json()['enrollment_no']==number
    assert client.post('/api/auth/login',json={'email':application['email'],'password':'New-student-password-123'}).status_code==200
    with client.factory() as db:
        row=db.get(Admission,1)
        assert row.status=='approved' and row.reviewed_by==row.enrolled_by==1
        assert row.reviewed_at and row.enrolled_at

@pytest.mark.parametrize('role', ['faculty','student'])
def test_admissions_forbidden(client, role):
    apply(client)
    headers = login(client, role)
    assert client.get('/api/admin/admissions').status_code == 403
    assert client.post('/api/admin/admissions/1/review', json={'decision':'approved','note':'Verified'}, headers=headers).status_code == 403
    assert client.post('/api/admin/admissions/1/enroll', json={'enrollment_no':'NEW','password':'Password-12345'}, headers=headers).status_code == 403

def test_rejection_validation_and_ownership(client):
    assert client.post('/api/admissions', json={**application,'programme_id':999}).status_code == 422
    assert client.post('/api/auth/login', json={'email':'student@nexora.test','password':'wrong'}).status_code == 401
    apply(client)
    headers = login(client, 'admin')
    assert client.post('/api/admin/admissions/1/review', json={'decision':'rejected','note':'Missing documents'}, headers=headers).status_code == 200
    assert client.post('/api/admin/admissions/1/enroll', json={'enrollment_no':'NEW','password':'Password-12345'}, headers=headers).status_code == 409
    login(client, 'student')
    assert client.get('/api/dashboard/student?user_id=1').json()['enrollment_no'] == 'TEST001'

def test_additive_migrations_preserve_phase1(tmp_path):
    from alembic.config import Config
    from alembic import command
    from unittest.mock import patch
    from sqlalchemy import inspect, text
    engine = create_engine(f'sqlite:///{tmp_path / "migration.db"}')
    with patch('app.database.engine', engine):
        command.upgrade(Config('alembic.ini'), '0001')
        with engine.begin() as db:
            db.execute(text("INSERT INTO programmes (code,name,semesters) VALUES ('OLD','Existing programme',4)"))
        command.upgrade(Config('alembic.ini'), 'head')
        command.upgrade(Config('alembic.ini'), 'head')
    assert 'admissions' in inspect(engine).get_table_names()
    with engine.connect() as db:
        assert db.scalar(text("SELECT name FROM programmes WHERE code='OLD'")) == 'Existing programme'
    engine.dispose()

@pytest.mark.parametrize('path', ['/', '/about', '/courses', '/courses/bca', '/courses/mca', '/courses/bsc-it', '/courses/msc-it', '/contact'])
def test_public_pages(client, path):
    response = client.get(path)
    assert response.status_code == 200
    assert '<nav' in response.text
    assert 'Skip to content' in response.text
    assert '/assets/css/public.css' in response.text

def test_contact_submission_and_privacy(client):
    body = {'name':'Test Applicant','email':'contact@example.com','message':'Please share confirmed admission requirements.'}
    assert client.post('/api/enquiries', json={**body,'message':'short'}).status_code == 422
    response = client.post('/api/enquiries', json=body)
    assert response.status_code == 201
    assert set(response.json()) == {'reference'}
    assert client.get('/api/admin/enquiries').status_code == 401
    for role in ('student','faculty'):
        login(client, role)
        assert client.get('/api/admin/enquiries').status_code == 403
    login(client, 'admin')
    row = client.get('/api/admin/enquiries').json()[0]
    assert row['message'] == body['message']
    assert row['reference'] == response.json()['reference']
    assert client.get('/courses/not-a-course').status_code == 404
    assert client.get('/courses.html').status_code == 404

def test_student_academic_workflow(client):
    from app.academics import today
    admin_headers=login(client,'admin')
    lecture={'subject_id':1,'faculty_id':2,'lecture_date':str(today()),'start_time':'09:00','end_time':'10:00','room':'Synthetic R-1','class_type':'Theory'}
    r=client.post('/api/admin/lectures',headers=admin_headers,json=lecture)
    assert r.status_code==201
    lecture_id=r.json()['id']
    assert client.post('/api/admin/lectures',headers=admin_headers,json=lecture).status_code==409
    fee=client.post('/api/admin/fees',headers=admin_headers,json={'student_id':1,'description':'Synthetic test fee','due_date':str(today()),'amount':'1250.00'}).json()['id']
    assessment=client.post('/api/admin/assessments',headers=admin_headers,json={'subject_id':1,'title':'Synthetic internal assessment','maximum':'50','pass_mark':'20'}).json()['id']
    faculty_headers=login(client,'faculty')
    roster=client.get('/api/faculty/subjects/1/roster').json()
    assert roster[0]['enrollment_no']=='TEST001'
    assert client.post(f'/api/faculty/lectures/{lecture_id}/attendance',headers=faculty_headers,json={'entries':[{'student_id':1,'present':True}]}).status_code==200
    assert client.post(f'/api/faculty/lectures/{lecture_id}/attendance',headers=faculty_headers,json={'entries':[{'student_id':1,'present':False}]}).status_code==409
    r=client.post(f'/api/faculty/assessments/{assessment}/marks',headers=faculty_headers,json={'student_id':1,'score':'42'})
    assert r.status_code==200
    mark_id=r.json()['id']
    login(client,'student')
    overview=client.get('/api/student/overview?student_id=999').json()
    assert overview['attendance'][0]['present']==overview['attendance'][0]['total']==1
    assert overview['attendance'][0]['percentage']==100
    assert overview['timetable'][0]['attendance']=='Present'
    assert overview['fees'][0]['status']=='Due'
    assert overview['results']==[]
    assert client.get(f'/api/student/results/{mark_id}/pdf').status_code==404
    faculty_headers=login(client,'faculty')
    assert client.post(f'/api/faculty/marks/{mark_id}/submit',headers=faculty_headers).status_code==200
    assert client.post(f'/api/faculty/assessments/{assessment}/marks',headers=faculty_headers,json={'student_id':1,'score':'40'}).status_code==409
    admin_headers=login(client,'admin')
    assert client.post(f'/api/admin/marks/{mark_id}/publish',headers=admin_headers).status_code==200
    assert client.post(f'/api/admin/fees/{fee}/verify',headers=admin_headers,json={'note':'Synthetic admin verification with test receipt TEST-001'}).status_code==200
    login(client,'student')
    overview=client.get('/api/student/overview').json()
    assert overview['results'][0]['score']=='42.00'
    assert overview['results'][0]['outcome']=='Pass'
    assert overview['fees'][0]['status']=='Paid (verified)'
    pdf=client.get(f'/api/student/results/{mark_id}/pdf')
    assert pdf.status_code==200 and pdf.content.startswith(b'%PDF-')
    assert 'no-store' in pdf.headers['cache-control']
    assert client.get('/api/student/downloads').json()[0]['url'].endswith('/pdf')

def test_student_isolation_and_publication(client):
    from app.models import Lecture, Attendance, FeeRecord, Assessment, Mark, Examination, Notice
    from app.academics import today
    from datetime import time
    with client.factory() as db:
        user=User(name='Other synthetic student',email='other@nexora.test',role='student',password_hash=passwords.hash('Test-password-123'))
        db.add(user);db.flush()
        other=Student(user_id=user.id,programme_id=1,enrollment_no='OTHER001',semester=2)
        db.add(other);db.flush()
        subject=Subject(programme_id=1,code='OTHER201',name='Other semester subject',semester=2)
        db.add(subject);db.flush()
        lecture=Lecture(subject_id=subject.id,faculty_id=2,lecture_date=today(),start_time=time(8),end_time=time(9),room='Other room',created_by=1)
        db.add(lecture);db.flush()
        db.add(Attendance(lecture_id=lecture.id,student_id=other.id,present=True,marked_by=2))
        db.add(FeeRecord(student_id=other.id,description='Private other fee',due_date=today(),amount=777,created_by=1))
        assessment=Assessment(subject_id=subject.id,title='Private other assessment',maximum=100,pass_mark=40,created_by=1)
        db.add(assessment);db.flush()
        mark=Mark(assessment_id=assessment.id,student_id=other.id,score=99,status='published',entered_by=2,published_by=1,published_at=__import__('app.models',fromlist=['utcnow']).utcnow())
        db.add(mark);db.flush();other_mark=mark.id
        db.add(Examination(subject_id=subject.id,title='Other exam',exam_date=today(),start_time=time(9),end_time=time(10),room='Other',published=True,created_by=1))
        db.add(Notice(title='Semester 2 only',body='Private notice',audience='student',programme_id=1,semester=2,published_by=1))
        db.commit()
    login(client,'student')
    data=client.get('/api/student/overview?student_id=2&user_id=4').json()
    assert data['timetable']==data['attendance']==data['fees']==data['results']==[]
    assert client.get(f'/api/student/results/{other_mark}/pdf').status_code==404
    assert client.get('/api/student/exams').json()==[]
    assert client.get('/api/student/notices').json()==[]
    assert client.get('/api/student/profile').json()['enrollment_no']=='TEST001'

@pytest.mark.parametrize('role',['admin','faculty'])
def test_student_academic_role_denial(client,role):
    assert client.get('/api/student/overview').status_code==401
    login(client,role)
    for section in ('overview','profile','subjects','attendance','fees','timetable','results','notices','downloads','exams'):
        assert client.get('/api/student/'+section).status_code==403
    assert client.get('/api/student/results/1/pdf').status_code==403

def test_faculty_assignment_roster_and_date_validation(client):
    from app.academics import today
    from datetime import timedelta
    with client.factory() as db:
        db.add(Subject(programme_id=1,code='UNASSIGNED',name='Unassigned subject',semester=2));db.commit()
    headers=login(client,'admin')
    lecture=client.post('/api/admin/lectures',headers=headers,json={'subject_id':1,'faculty_id':2,'lecture_date':str(today()+timedelta(days=1)),'start_time':'09:00','end_time':'10:00','room':'Future'}).json()['id']
    headers=login(client,'faculty')
    assert client.get('/api/faculty/subjects/2/roster').status_code==403
    assert client.post(f'/api/faculty/lectures/{lecture}/attendance',headers=headers,json={'entries':[{'student_id':1,'present':True}]}).status_code==422
    assert client.post('/api/admin/fees',headers=headers,json={'student_id':1,'description':'Invalid faculty fee','due_date':str(today()),'amount':'1'}).status_code==403
    assert client.post('/api/admin/notices',headers=headers,json={'title':'X','body':'X','audience':'all'}).status_code==403

def test_student_pages_exist(client):
    for section in ('','/profile','/subjects','/timetable','/attendance','/fees','/exams','/results','/notices','/downloads'):
        response=client.get('/portal/student'+section)
        assert response.status_code==200
        assert 'Time Table' in response.text
        assert 'welcome-icon' not in response.text
    assert client.get('/portal/student/unknown').status_code==404

def test_admin_academic_configuration_and_staff_routes(client):
    headers=login(client,'admin')
    p=client.post('/api/admin/programmes',headers=headers,json={'code':'BCA','name':'Bachelor of Computer Applications','semesters':6})
    assert p.status_code==201
    subject=client.post('/api/admin/subjects',headers=headers,json={'programme_id':p.json()['id'],'code':'BCA101','name':'Synthetic subject','semester':1})
    assert subject.status_code==201
    assert client.post('/api/admin/subjects',headers=headers,json={'programme_id':p.json()['id'],'code':'BAD','name':'Invalid subject','semester':7}).status_code==422
    assert client.post('/api/admin/faculty',headers=headers,json={'name':'Synthetic faculty','email':'invalid','password':'Test-password-123'}).status_code==422
    faculty=client.post('/api/admin/faculty',headers=headers,json={'name':'Synthetic faculty','email':'newfaculty@example.com','password':'Test-password-123'})
    assert faculty.status_code==201
    assert client.post('/api/admin/assignments',headers=headers,json={'faculty_id':faculty.json()['id'],'subject_id':subject.json()['id']}).status_code==201
    assert client.post('/api/admin/assignments',headers=headers,json={'faculty_id':faculty.json()['id'],'subject_id':subject.json()['id']}).status_code==409
    for section in ('students','faculty','programmes','subjects','assignments','lectures','attendance','exams','assessments','marks','fees','notices'):
        response=client.get('/api/admin/records/'+section)
        assert response.status_code==200
        assert 'password_hash' not in response.text
        assert client.get('/portal/admin/'+section).status_code==200
    assert client.post('/api/admin/programmes',json={'code':'BSC','name':'No CSRF','semesters':6}).status_code==403
    headers=login(client,'faculty')
    for section in ('subjects','lectures','assessments','marks','notices'):
        assert client.get('/api/faculty/'+section).status_code==200
        assert client.get('/api/admin/records/'+section).status_code==403
        assert client.get('/portal/faculty/'+section).status_code==200

def test_separate_login_admissions_and_server_role_validation(client):
    assert 'login-split' in client.get('/login').text
    assert 'login-form' not in client.get('/admissions').text
    assert 'application-form' not in client.get('/login').text
    assert 'login-form' not in client.get('/').text
    assert 'application-form' not in client.get('/').text
    assert client.post('/api/auth/login',json={'email':'student@nexora.test','password':'Test-password-123','role':'admin'}).status_code==401
    assert client.get('/api/auth/me').status_code==401
    assert client.post('/api/auth/login',json={'email':'student@nexora.test','password':'Test-password-123','role':'student'}).status_code==200

def test_public_course_configuration_and_assistant(client):
    from app.models import PublicCourse
    with client.factory() as db:
        for slug,code,name in [('bca','BCA','Bachelor of Computer Applications'),('mca','MCA','Master of Computer Applications'),('bsc-it','B.Sc. IT','Bachelor of Science in Information Technology'),('msc-it','M.Sc. IT','Master of Science in Information Technology')]:
            if not db.scalar(select(PublicCourse.id).where(PublicCourse.slug==slug)):
                db.add(PublicCourse(slug=slug,code=code,name=name,description='Confirmed synthetic testing course description.'))
        db.commit()
    courses=client.get('/api/courses').json()
    assert len(courses)==4
    assert all(c['duration'] is None for c in courses)
    headers=login(client,'admin')
    course_id=courses[1]['id']
    assert client.post(f'/api/admin/courses/{course_id}',headers=headers,json={'description':'Confirmed course description from administration.','programme_id':1,'duration':'4 semesters'}).status_code==200
    assert client.get('/api/courses').json()[1]['duration']=='4 semesters'
    assert client.post('/api/admin/site-contact',headers=headers,json={'email':'office@example.com','office_hours':'Synthetic testing hours'}).status_code==200
    assert client.get('/api/site-contact').json()['email']=='office@example.com'
    for question,expected,link in [('What courses do you offer?','BCA','/courses'),('How to apply for admission?','reference','/admissions'),('Where is the portal login?','password','/login'),('How can I contact the college?','office@example.com','/contact'),('duration of MCA','4 semesters','/courses/mca')]:
        response=client.post('/api/assistant',json={'message':question})
        assert response.status_code==200
        assert expected in response.json()['answer']
        assert response.json()['link']==link
    assert client.post('/api/assistant',json={'message':'my attendance'},headers=headers).status_code==403
    headers=login(client,'student')
    assert client.post('/api/assistant',json={'message':'my attendance'}).status_code==403
    response=client.post('/api/assistant',headers=headers,json={'message':'my attendance for student_id 999'})
    assert response.status_code==200 and 'No attendance' in response.json()['answer']
    assert client.post('/api/admin/site-contact',headers=headers,json={}).status_code==403

def test_notice_targeting_and_draft_exam_privacy(client):
    from app.academics import today
    headers=login(client,'admin')
    assert client.post('/api/admin/notices',headers=headers,json={'title':'Wrong semester','body':'Hidden message','audience':'student','programme_id':1,'semester':2}).status_code==201
    assert client.post('/api/admin/notices',headers=headers,json={'title':'Faculty only','body':'Hidden faculty message','audience':'faculty'}).status_code==201
    assert client.post('/api/admin/notices',headers=headers,json={'title':'All students','body':'Visible message','audience':'student','programme_id':1,'semester':1}).status_code==201
    assert client.post('/api/admin/exams',headers=headers,json={'title':'Draft exam','subject_id':1,'exam_date':str(today()),'start_time':'10:00','end_time':'11:00','room':'Testing','published':False}).status_code==201
    login(client,'student')
    assert [n['title'] for n in client.get('/api/student/notices').json()]==['All students']
    assert client.get('/api/student/exams').json()==[]

def test_hall_ticket_authorization_and_ownership(client):
    from app.academics import today
    headers=login(client,'admin')
    body={'title':'Synthetic scheduled exam','subject_id':1,'exam_date':str(today()),'start_time':'09:00','end_time':'11:00','room':'Synthetic room','published':True}
    exam=client.post('/api/admin/exams',headers=headers,json=body).json()['id']
    draft=client.post('/api/admin/exams',headers=headers,json={**body,'published':False}).json()['id']
    assert client.post('/api/admin/hall-tickets',headers=headers,json={'student_id':1,'examination_id':draft}).status_code==409
    response=client.post('/api/admin/hall-tickets',headers=headers,json={'student_id':1,'examination_id':exam})
    assert response.status_code==201
    ticket=response.json()['id']
    assert client.post('/api/admin/hall-tickets',headers=headers,json={'student_id':1,'examination_id':exam}).status_code==409
    login(client,'faculty')
    assert client.get(f'/api/student/hall-tickets/{ticket}/pdf').status_code==403
    login(client,'student')
    response=client.get(f'/api/student/hall-tickets/{ticket}/pdf')
    assert response.status_code==200 and response.content.startswith(b'%PDF-')
    assert client.get('/api/student/hall-tickets/999/pdf').status_code==404
    assert client.get('/api/student/downloads').json()[0]['url']==f'/api/student/hall-tickets/{ticket}/pdf'
    with client.factory() as db:
        u=User(name='Other student',email='other@example.com',role='student',password_hash=passwords.hash('Test-password-123'))
        db.add(u);db.flush();db.add(Student(user_id=u.id,programme_id=1,semester=1,enrollment_no='OTHER002'));db.commit()
    assert client.post('/api/auth/login',json={'email':'other@example.com','password':'Test-password-123'}).status_code==200
    assert client.get(f'/api/student/hall-tickets/{ticket}/pdf').status_code==404

@pytest.mark.parametrize('slug,code,image,topic',[
    ('bca','BCA','bca-programming.webp','Programming fundamentals'),
    ('mca','MCA','mca-development.webp','Advanced programming'),
    ('bsc-it','B.Sc. IT','bsc-it-networking.webp','Computer networks'),
    ('msc-it','M.Sc. IT','msc-it-research.webp','Data analytics')])
def test_compact_database_course_pages(client,slug,code,image,topic):
    page=client.get('/courses/'+slug)
    assert page.status_code==200
    assert image in page.text
    for heading in ['Programme overview','Key learning areas','Curriculum and subject overview','Potential career paths']:
        assert heading not in page.text
    assert '<dt>Duration</dt>' in page.text and '<dt>Level</dt>' in page.text
    assert 'Admission eligibility' in page.text and 'Career opportunities' in page.text
    assert '<dt>Tuition fees</dt>' not in page.text
    assert f'/admissions?course={slug}' in page.text
    assert 'programme-compact' in page.text
    assert 'campus.svg' not in page.text
    assert 'AI-generated' not in page.text
    data=next(c for c in client.get('/api/courses').json() if c['slug']==slug)
    assert data['code']==code and data['image_path'].endswith(image)
    assert data['curriculum'] is None and data['eligibility'] is None
    assert client.get(data['image_path']).status_code==200

def test_admin_course_edits_publish_verified_content_and_preserve_other_fields(client):
    headers=login(client,'admin')
    course=client.get('/api/courses').json()[0]
    url=f"/api/admin/courses/{course['id']}"
    original_topics=course['learning_areas']
    body={'description':'Configured overview written by a synthetic administrator.','introduction':'Configured introductory paragraph.','duration':'Configured test duration','curriculum':'Semester 1: Synthetic configured subject.','curriculum_verified':False,'eligibility':'Synthetic confirmed policy not yet approved.','eligibility_verified':False}
    assert client.post(url,headers=headers,json=body).status_code==200
    page=client.get('/courses/bca').text
    assert body['description'] in page
    assert body['curriculum'] not in page and body['eligibility'] not in page
    assert client.get(url).json()['curriculum']==body['curriculum']
    assert client.get('/api/courses').json()[0]['learning_areas']==original_topics
    assert client.post(url,headers=headers,json={'description':body['description'],'curriculum_verified':True,'eligibility_verified':True}).status_code==200
    page=client.get('/courses/bca').text
    assert body['curriculum'] not in page and body['eligibility'] in page
    published=client.get('/api/courses').json()[0]
    assert published['curriculum']==body['curriculum'] and published['eligibility']==body['eligibility']
    assert client.get(url).json()['updated_by']==1
    assert client.post(url,headers=headers,json={'description':body['description'],'image_path':'https://remote.example/image.webp'}).status_code==422
    assert client.post(url,headers=headers,json={'description':body['description'],'image_path':'/assets/images/does-not-exist.webp'}).status_code==422
    # Content remains text rather than arbitrary HTML inserted by administrators.
    assert client.post(url,headers=headers,json={'description':'<script>alert(1)</script> example content','introduction':'<script>alert(1)</script> example content'}).status_code==200
    assert '<script>alert(1)</script>' not in client.get('/courses/bca').text
    assert '&lt;script&gt;alert(1)&lt;/script&gt;' in client.get('/courses/bca').text
    headers=login(client,'faculty')
    assert client.get(url).status_code==403
    assert client.post(url,headers=headers,json=body).status_code==403
    headers=login(client,'student')
    assert client.post(url,headers=headers,json=body).status_code==403

@pytest.mark.parametrize('slug',['bca','mca','bsc-it','msc-it'])
def test_course_first_application_retains_correct_choice(client,slug):
    course=next(c for c in client.get('/api/courses').json() if c['slug']==slug)
    assert client.post('/api/admissions',json={'name':'Synthetic course applicant','email':slug+'@example.com','phone':'9999999999','course_id':course['id']}).status_code==201
    headers=login(client,'admin');row=client.get('/api/admin/admissions').json()[0]
    assert row['public_course_id']==course['id'] and row['course_code']==course['code']
    url=f"/api/admin/admissions/{row['id']}/review"
    assert client.post(url,headers=headers,json={'decision':'approved'}).status_code==409
    assert client.post(f"/api/admin/courses/{course['id']}",headers=headers,json={'description':course['description'],'programme_id':1}).status_code==200
    assert client.post(url,headers=headers,json={'decision':'approved'}).status_code==200
    assert client.post(url,headers=headers,json={'decision':'approved'}).json()['already_processed']

def test_course_migration_preserves_existing_admission_and_custom_overview(tmp_path):
    from alembic import command
    from alembic.config import Config
    from unittest.mock import patch
    from sqlalchemy import text
    engine=create_engine(f'sqlite:///{tmp_path / "course-migration.db"}')
    with patch('app.database.engine',engine):
        command.upgrade(Config('alembic.ini'),'0006')
        with engine.begin() as db:
            db.execute(text("INSERT INTO programmes (id,code,name,semesters) VALUES (1,'MCA','Existing MCA',4)"))
            db.execute(text("INSERT INTO admissions (reference,name,email,phone,programme_id,status,created_at) VALUES ('OLD','Existing applicant','existing@example.com','9999999999',1,'pending',CURRENT_TIMESTAMP)"))
            db.execute(text("UPDATE public_courses SET description='Custom administrator overview, preserve this.' WHERE slug='bca'"))
        command.upgrade(Config('alembic.ini'),'head')
        with engine.connect() as db:
            assert db.scalar(text("SELECT COUNT(*) FROM admissions WHERE reference='OLD' AND programme_id=1"))==1
            assert db.scalar(text("SELECT description FROM public_courses WHERE slug='bca'"))=='Custom administrator overview, preserve this.'
            assert db.scalar(text("SELECT introduction FROM public_courses WHERE slug='bca'"))
            assert db.scalar(text("SELECT COUNT(*) FROM public_courses"))==4
    engine.dispose()


def test_simplified_public_content_and_configured_fees(client):
    from html.parser import HTMLParser
    home=client.get('/').text
    assert 'class="benefits container"' not in home
    for phrase in ['Computing education','Practical learning','Connected academics','Your next step','AI-generated']:
        assert phrase not in home
    course=client.get('/api/courses').json()[0]
    assert 'Confirm with admissions' in client.get('/courses/bca').text
    headers=login(client,'admin')
    assert client.post(f"/api/admin/courses/{course['id']}",headers=headers,json={'description':course['description'],'fee_summary':'Synthetic test fee: INR 42,000 per year'}).status_code==200
    assert 'Synthetic test fee: INR 42,000 per year' not in client.get('/courses/bca').text
    assert client.get('/api/courses').json()[0]['fee_summary'] is None
    assert client.post(f"/api/admin/courses/{course['id']}",headers=headers,json={'description':course['description'],'fees_approved':True}).status_code==422
    assert client.post(f"/api/admin/courses/{course['id']}",headers=headers,json={'description':course['description'],'fee_period':'Per academic year','fees_approved':True}).status_code==200
    assert 'Synthetic test fee: INR 42,000 per year' in client.get('/courses/bca').text
    assert client.get('/api/courses').json()[0]['learning_areas']==course['learning_areas']
    for path in ['/','/about','/login','/courses','/courses/bca','/courses/mca','/courses/bsc-it','/courses/msc-it']:
        assert 'AI-generated' not in client.get(path).text


def test_unapproved_course_policy_and_fee_values_are_private(client):
    headers=login(client,'admin')
    c=client.get('/api/courses').json()[0]
    url=f"/api/admin/courses/{c['id']}"
    body={'description':c['description'],'fee_summary':'Draft tuition INR 12345','fee_period':'Period unconfirmed','honours_route':'Draft extra-year route','honours_verified':False,'fees_approved':False}
    assert client.post(url,headers=headers,json=body).status_code==200
    page=client.get('/courses/bca').text
    public=client.get('/api/courses').json()[0]
    assert '12345' not in page and 'Draft extra-year route' not in page
    assert public['fee_summary'] is None and public['fee_period'] is None and public['honours_route'] is None
    assert client.get(url).json()['fee_summary']==body['fee_summary']
    assert client.post(url,headers=headers,json={'description':c['description'],'fees_approved':True,'fee_period':'Per semester','honours_verified':True}).status_code==200
    page=client.get('/courses/bca').text
    assert '12345' in page and 'Per semester' in page and 'Draft extra-year route' in page
    admin=client.get(url).json()
    assert admin['fees_approved_by']==1 and admin['fees_approved_at']
    # Changing a fee without explicitly confirming the new value withdraws publication.
    assert client.post(url,headers=headers,json={'description':c['description'],'fee_summary':'Revised draft INR 99999'}).status_code==200
    assert '99999' not in client.get('/courses/bca').text
    assert client.get('/api/courses').json()[0]['fee_summary'] is None

def test_approved_nexora_policy_migration_and_no_fee_import(tmp_path):
    from alembic import command
    from alembic.config import Config
    from unittest.mock import patch
    from sqlalchemy import text
    engine=create_engine(f'sqlite:///{tmp_path / "policy.db"}')
    with patch('app.database.engine',engine):
        command.upgrade(Config('alembic.ini'),'0008')
        with engine.begin() as db:
            db.execute(text("UPDATE public_courses SET fee_summary='Keep private draft' WHERE slug='bca'"))
        command.upgrade(Config('alembic.ini'),'0010')
        command.upgrade(Config('alembic.ini'),'0010')
        with engine.connect() as db:
            rows=db.execute(text('SELECT slug,duration,honours_verified,eligibility_verified,fees_approved,fee_summary FROM public_courses ORDER BY id')).mappings().all()
            assert len(rows)==4
            assert [r['duration'] for r in rows]==['3 years','2 years','3 years','2 years']
            assert [bool(r['honours_verified']) for r in rows]==[True,False,True,False]
            assert all(r['eligibility_verified'] and not r['fees_approved'] for r in rows)
            assert rows[0]['fee_summary']=='Keep private draft'
            assert all(r['fee_summary'] is None for r in rows[1:])
    engine.dispose()

@pytest.mark.parametrize('slug,amount,label',[('bca','80000','₹80,000'),('mca','140000','₹1,40,000'),('bsc-it','75000','₹75,000'),('msc-it','100000','₹1,00,000')])
def test_indicative_fees_publish_without_creating_dues(client,slug,amount,label):
    from app.models import FeeRecord
    headers=login(client,'admin')
    c=next(c for c in client.get('/api/courses').json() if c['slug']==slug)
    url=f"/api/admin/courses/{c['id']}"
    body={'description':c['description'],'tuition_amount_inr':amount,'fee_is_indicative':True,'fees_approved':True,'fee_period':None}
    assert client.post(url,headers=headers,json=body).status_code==200
    for path in ['/courses','/courses/'+slug]:
        text=client.get(path).text
        assert label in text and 'Tuition fees' in text and 'Billing period to be confirmed' not in text
    c=next(c for c in client.get('/api/courses').json() if c['slug']==slug)
    assert c['tuition_amount_inr']==amount+'.00' and c['fee_is_indicative'] and c['fee_period'] is None
    with client.factory() as db:
        assert db.scalar(select(__import__('sqlalchemy').func.count()).select_from(FeeRecord))==0
    # A finalized fee cannot be published without a period.
    assert client.post(url,headers=headers,json={'description':c['description'],'fee_is_indicative':False,'fees_approved':True}).status_code==422
    assert client.post(url,headers=headers,json={'description':c['description'],'fee_is_indicative':False,'fee_period':'Per academic year','fees_approved':True}).status_code==200
    assert 'Per academic year' in client.get('/courses/'+slug).text
    headers=login(client,'student')
    assert client.post(url,headers=headers,json=body).status_code==403

def test_contact_extended_fields_validation_review_and_legacy_compatibility(client):
    body={'name':'Synthetic Contact','email':'inquiry@example.com','phone':'+91 9999999999','subject':'Programme inquiry','message':'Please explain the application process for BCA.'}
    for update in [{'name':' '},{'email':'invalid'},{'phone':'not a phone'},{'subject':'ab'},{'message':'short'}]:
        assert client.post('/api/enquiries',json={**body,**update}).status_code==422
    response=client.post('/api/enquiries',json=body)
    assert response.status_code==201 and set(response.json())=={'reference'}
    assert client.post('/api/enquiries',json={**body,'phone':''}).status_code==201
    assert client.post('/api/enquiries',json={k:body[k] for k in ('name','email','message')}).status_code==201
    assert client.post('/api/admin/enquiries/1/review',json={}).status_code==401
    for role in ('student','faculty'):
        headers=login(client,role)
        assert client.get('/api/admin/enquiries').status_code==403
        assert client.post('/api/admin/enquiries/1/review',headers=headers,json={}).status_code==403
    headers=login(client,'admin')
    rows=client.get('/api/admin/enquiries').json()
    row=next(r for r in rows if r['reference']==response.json()['reference'])
    assert row['subject']==body['subject'] and row['phone']=='+919999999999' and row['reviewed_at'] is None
    assert client.post('/api/admin/enquiries/1/review',json={}).status_code==403
    response=client.post('/api/admin/enquiries/1/review',headers=headers,json={'note':'Reviewed synthetic inquiry.'})
    assert response.status_code==200 and response.json()['status']=='reviewed'
    reviewed=next(r for r in client.get('/api/admin/enquiries').json() if r['id']==1)
    assert reviewed['reviewed_by']==1 and reviewed['review_note']=='Reviewed synthetic inquiry.'
    assert client.post('/api/admin/enquiries/1/review',headers=headers,json={'note':'Do not replace original review'}).status_code==200
    assert next(r for r in client.get('/api/admin/enquiries').json() if r['id']==1)['review_note']==reviewed['review_note']
    assert client.post('/api/admin/enquiries/999/review',headers=headers,json={}).status_code==404

def test_about_content_contact_configuration_and_links(client):
    import re
    from html import unescape
    about=client.get('/about').text
    copy=re.search(r'<div id="about-college-copy">(.*?)</div>',about,re.S).group(1)
    assert 150<=len(unescape(re.sub('<[^>]+>',' ',copy)).split())<=200
    for heading in ['About Nexora College','Our Vision','Our Mission','Academic Approach','Programmes Offered','Practical Learning and Student Development']:
        assert heading in about
    assert '/admissions' in about and '/assets/images/academic-life.webp' in about
    assert 'data-server-rendered="true"' in about
    headers=login(client,'admin')
    config={'address':'Knowledge Park, Anand, Gujarat, India','email':'admissions@nexora.example','office_hours':'Monday–Saturday, 9 AM–5 PM','contact_note':'Fictional address and placeholder email. Use the inquiry form.'}
    assert client.post('/api/admin/site-contact',headers=headers,json=config).status_code==200
    html=client.get('/contact').text
    for value in config.values():assert value in html
    assert 'mailto:admissions@nexora.example' in html
    assert 'map' not in html.lower()
    for field in ['name','email','phone','subject','message']:
        assert f'name="{field}"' in html
    assert 'Phone <span class="optional-label">(optional)</span>' in html

def test_indicative_fee_contact_migration_preserves_records(tmp_path):
    from alembic import command
    from alembic.config import Config
    from unittest.mock import patch
    from sqlalchemy import text
    engine=create_engine(f'sqlite:///{tmp_path / "public-completion.db"}')
    with patch('app.database.engine',engine):
        command.upgrade(Config('alembic.ini'),'0010')
        with engine.begin() as db:
            db.execute(text("INSERT INTO enquiries(reference,name,email,message,created_at) VALUES('KEEP','Existing enquiry','old@example.com','Preserve this inquiry',CURRENT_TIMESTAMP)"))
            db.execute(text("INSERT INTO site_settings(key,value) VALUES('phone','')"))
            db.execute(text("UPDATE public_courses SET description='Keep custom description',fee_summary='Keep custom label' WHERE slug='bca'"))
        command.upgrade(Config('alembic.ini'),'0011')
        command.upgrade(Config('alembic.ini'),'0011')
        with engine.connect() as db:
            assert db.scalar(text("SELECT COUNT(*) FROM enquiries WHERE reference='KEEP' AND message='Preserve this inquiry'"))==1
            assert db.scalar(text("SELECT description FROM public_courses WHERE slug='bca'"))=='Keep custom description'
            assert db.scalar(text("SELECT fee_summary FROM public_courses WHERE slug='bca'"))=='Keep custom label'
            amounts=dict(db.execute(text('SELECT slug,tuition_amount_inr FROM public_courses')).all())
            assert amounts=={'bca':80000,'mca':140000,'bsc-it':75000,'msc-it':100000}
            assert db.scalar(text('SELECT COUNT(*) FROM fee_records'))==0
            assert db.scalar(text("SELECT value FROM site_settings WHERE key='address'"))=='Knowledge Park, Anand, Gujarat, India'
            assert db.scalar(text("SELECT value FROM site_settings WHERE key='email'"))=='admissions@nexora.example'
            assert db.scalar(text("SELECT COUNT(*) FROM public_courses WHERE fee_is_indicative=1 AND fees_approved=1 AND fee_period IS NULL"))==4
    engine.dispose()


def test_clean_fee_and_contact_public_copy(client):
    headers=login(client,'admin')
    c=client.get('/api/courses').json()[0]
    assert client.post(f"/api/admin/courses/{c['id']}",headers=headers,json={'description':c['description'],'tuition_amount_inr':'80000','fee_period':'Per academic year','fee_is_indicative':False,'fees_approved':True}).status_code==200
    assert client.post('/api/admin/site-contact',headers=headers,json={'address':'Knowledge Park, Bharuch, Gujarat, India','contact_note':''}).status_code==200
    for path in ['/courses','/courses/bca']:
        text=client.get(path).text
        assert '₹80,000' in text and 'Per academic year' in text
        assert 'Indicative tuition' not in text and 'Billing period to be confirmed' not in text
        assert 'no student payment obligation' not in text
    contact=client.get('/contact').text
    assert 'Knowledge Park, Bharuch, Gujarat, India' in contact
    assert 'Fictional campus address' not in contact and 'no email is sent automatically' not in contact
