"""Student changes preserve admission/enrollment history and never issue credentials."""
import csv
import hashlib
import io
import json
from sqlalchemy import select,func,exists,and_,or_
from sqlalchemy.exc import IntegrityError,OperationalError
from sqlalchemy.orm.exc import StaleDataError
from fastapi import HTTPException
from .models import (Student,User,Programme,Subject,FacultyAssignment,Admission,
                     AdmissionHistory,Enrollment,AdmissionCycle,StudentHistory,utcnow)

CONTACT_FIELDS=('phone','address','city','state','postal_code','emergency_contact_name','emergency_contact_number')
PERSONAL_FIELDS=('first_name','middle_name','last_name','date_of_birth','gender',*CONTACT_FIELDS)
ACADEMIC_FIELDS=('programme_id','semester','academic_year','batch','roll_number','section','admission_date','expected_graduation_year')
TRANSITIONS={
    'pending':('active','on_hold','withdrawn'),
    'active':('on_hold','graduated','withdrawn'),
    'on_hold':('active','withdrawn'),
    'graduated':(), 'withdrawn':(),
}


def commit(db):
    try:db.commit()
    except (IntegrityError,StaleDataError,OperationalError):
        db.rollback()
        raise HTTPException(409,'A conflicting record or concurrent change prevented saving. Refresh and review before retrying.') from None


def get_student(db,student_id,lock=False):
    query=select(Student).where(Student.id==student_id)
    if lock:query=query.with_for_update().execution_options(populate_existing=True)
    row=db.scalar(query)
    if row is None:raise HTTPException(404,'Student record not found')
    return row


def own_student(db,user):
    row=db.scalar(select(Student).where(Student.user_id==user.id))
    if row is None:raise HTTPException(404,'Student profile is not linked. Contact admissions.')
    return row


def check_version(row,version):
    if row.version!=version:raise HTTPException(409,'This profile changed since it was loaded. Refresh before editing.')


def audit(db,row,actor,action,fields,reason=None):
    # Field names only: do not duplicate private old/new contact or identity data.
    db.add(StudentHistory(student_id=row.id if row else None,actor_id=actor.id,
        action=action,changed_fields=sorted(fields),reason=reason))


def touched(row,actor):
    row.version+=1;row.updated_at=utcnow();row.updated_by=actor.id


def completion(row):
    # Optional DOB/gender/emergency details never reduce the completion score.
    missing=[name for name in ('phone','address','city','state','postal_code') if not getattr(row,name)]
    return round((5-len(missing))*100/5),missing


def summary(row,user,programme):
    return {'id':row.id,'name':user.name,'email':user.email,'enrollment_no':row.enrollment_no,
        'programme_id':row.programme_id,'programme':programme.name,'programme_code':programme.code,
        'semester':row.semester,'batch':row.batch,'academic_year':row.academic_year,
        'section':row.section,'roll_number':row.roll_number,'enrollment_status':row.enrollment_status,
        'document_status':row.document_status,'account_status':user.account_status,
        'version':row.version,'profile_completeness':completion(row)[0],
        'created_at':row.created_at,'updated_at':row.updated_at}


def profile(db,row):
    user=db.get(User,row.user_id);programme=db.get(Programme,row.programme_id)
    result=summary(row,user,programme)
    admission=db.scalar(select(Admission).where(Admission.student_id==row.id))
    result.update({key:getattr(row,key) for key in (*PERSONAL_FIELDS,'user_id','admission_date',
        'expected_graduation_year','documents_verified_at','documents_verified_by','created_by','updated_by')})
    result['admission']=({'id':admission.id,'reference':admission.reference,'status':admission.status,
        'submitted_at':admission.created_at,'enrolled_at':admission.enrolled_at} if admission else None)
    result['allowed_semesters']=list(range(1,programme.semesters+1))
    result['completion_missing']=completion(row)[1]
    return result


def faculty_scope(user):
    # Existing assignments are programme+semester based, not cohort/section based.
    return exists(select(FacultyAssignment.id).join(Subject,Subject.id==FacultyAssignment.subject_id)
        .where(FacultyAssignment.faculty_id==user.id,Subject.programme_id==Student.programme_id,
               Subject.semester==Student.semester))


def faculty_data(row,user,programme):
    return {'id':row.id,'name':user.name,'enrollment_no':row.enrollment_no,
        'programme_id':programme.id,'programme':programme.name,'semester':row.semester,
        'roll_number':row.roll_number,'section':row.section,'batch':row.batch,
        'academic_year':row.academic_year,'enrollment_status':row.enrollment_status}


def query_students(q='',programme_id=None,semester=None,batch=None,status=None,academic_year=None,faculty=None):
    query=select(Student,User,Programme).join(User,Student.user_id==User.id).join(Programme,Student.programme_id==Programme.id)
    if faculty:query=query.where(faculty_scope(faculty))
    if q:
        term='%'+q.replace('\\','\\\\').replace('%','\\%').replace('_','\\_')+'%'
        columns=[User.name,Student.enrollment_no,Student.roll_number]
        if not faculty:columns.append(User.email)
        query=query.where(or_(*(column.ilike(term,escape='\\') for column in columns)))
    for column,value in ((Student.programme_id,programme_id),(Student.semester,semester),(Student.batch,batch),
                         (Student.enrollment_status,status),(Student.academic_year,academic_year)):
        if value is not None and value!='':query=query.where(column==value)
    return query


def list_students(db,*,page=1,per_page=25,sort='enrollment_no',direction='asc',faculty=None,**filters):
    query=query_students(faculty=faculty,**filters)
    total=db.scalar(select(func.count()).select_from(query.subquery()))
    column={'name':User.name,'enrollment_no':Student.enrollment_no,'semester':Student.semester,
            'batch':Student.batch,'created_at':Student.created_at,'roll_number':Student.roll_number}[sort]
    query=query.order_by(column.desc() if direction=='desc' else column.asc(),Student.id.asc()).offset((page-1)*per_page).limit(per_page)
    serializer=faculty_data if faculty else summary
    return {'items':[serializer(s,u,p) for s,u,p in db.execute(query)],'total':total,'page':page,'per_page':per_page}


def statistics(db):
    total=db.scalar(select(func.count()).select_from(Student))
    statuses=dict(db.execute(select(Student.enrollment_status,func.count()).group_by(Student.enrollment_status)).all())
    return {'total':total,'active':statuses.get('active',0),
        'pending_documents':db.scalar(select(func.count()).select_from(Student).where(Student.document_status!='verified')),
        'inactive_or_graduated':sum(v for k,v in statuses.items() if k!='active'),
        'by_course':[{'key':code,'count':count} for code,count in db.execute(select(Programme.code,func.count()).join(Student,Student.programme_id==Programme.id).group_by(Programme.id,Programme.code).order_by(Programme.code))],
        'by_semester':[{'key':str(semester),'count':count} for semester,count in db.execute(select(Student.semester,func.count()).group_by(Student.semester).order_by(Student.semester))],
        'by_status':[{'key':key,'count':value} for key,value in sorted(statuses.items())]}


def update_profile(db,row,body,actor,admin=False):
    check_version(row,body.expected_version)
    values=body.model_dump(exclude_unset=True,exclude={'expected_version','reason'})
    user=db.scalar(select(User).where(User.id==row.user_id).with_for_update().execution_options(populate_existing=True))
    name=values.pop('name',None)
    if any(key in values for key in ('first_name','middle_name','last_name')):
        parts={key:values.get(key,getattr(row,key)) for key in ('first_name','middle_name','last_name')}
        if bool(parts['first_name'])!=bool(parts['last_name']):raise HTTPException(422,'Supply first and last names together; existing full names are preserved until explicitly structured.')
        if parts['first_name']:
            combined=' '.join(filter(None,parts.values()))
            if len(combined)>120:raise HTTPException(422,'Combined name must not exceed 120 characters')
            if name and name!=combined:raise HTTPException(422,'Full name must match the structured name')
            name=combined
    changed=[]
    for key,value in values.items():
        if key not in (PERSONAL_FIELDS if admin else CONTACT_FIELDS):raise HTTPException(422,'Protected profile field')
        if getattr(row,key)!=value:setattr(row,key,value);changed.append(key)
    if name and name!=user.name:user.name=name;changed.append('name')
    if changed:
        touched(row,actor);audit(db,row,actor,'profile_corrected' if admin else 'contact_updated',changed,getattr(body,'reason',None));commit(db)
    return profile(db,row)


def roll_scope(row):
    if not row.roll_number:return None
    if not row.batch or not row.academic_year:raise HTTPException(422,'Assign academic year and batch before assigning a roll number')
    scope=[row.programme_id,row.semester,row.academic_year,row.batch.casefold(),(row.section or '').casefold(),row.roll_number.casefold()]
    return hashlib.sha256(json.dumps(scope,separators=(',',':')).encode()).hexdigest()


def update_enrollment(db,row,body,actor):
    check_version(row,body.expected_version)
    values=body.model_dump(exclude_unset=True,exclude={'expected_version','reason'})
    programme=db.get(Programme,values.get('programme_id',row.programme_id))
    if not programme:raise HTTPException(422,'Choose an existing academic programme')
    if not 1<=values.get('semester',row.semester)<=programme.semesters:raise HTTPException(422,'Semester is outside the configured programme range')
    changed=[]
    for key,value in values.items():
        if getattr(row,key)!=value:setattr(row,key,value);changed.append(key)
    if row.admission_date and row.expected_graduation_year and row.expected_graduation_year<row.admission_date.year:
        raise HTTPException(422,'Graduation year cannot precede admission')
    row.roll_scope_key=roll_scope(row)
    if changed:
        touched(row,actor);audit(db,row,actor,'enrollment_corrected',changed,body.reason);commit(db)
    return profile(db,row)


def change_status(db,row,body,actor):
    check_version(row,body.expected_version)
    if body.status!=row.enrollment_status:
        if body.status not in TRANSITIONS[row.enrollment_status]:raise HTTPException(409,'This enrollment transition is not permitted; terminal records require a separately reviewed re-enrollment process')
        previous=row.enrollment_status;row.enrollment_status=body.status;touched(row,actor)
        audit(db,row,actor,'status_'+previous+'_to_'+body.status,['enrollment_status'],body.reason);commit(db)
    return profile(db,row)


def verify_documents(db,row,body,actor):
    check_version(row,body.expected_version)
    if body.status!=row.document_status:
        row.document_status=body.status
        row.documents_verified_by=actor.id if body.status=='verified' else None
        row.documents_verified_at=utcnow() if body.status=='verified' else None
        touched(row,actor);audit(db,row,actor,'documents_'+body.status,['document_status'],body.reason);commit(db)
    return profile(db,row)


def new_student_metadata(row,application,actor,cycle):
    # Only source facts, no name splitting or invented academic/graduation policy.
    row.phone=application.phone;row.admission_date=utcnow().date();row.batch=cycle.code
    row.created_by=actor.id;row.updated_by=actor.id;row.updated_at=utcnow()
    row.enrollment_status='active';row.document_status='pending'


def reconcile_profile(db,row,body,actor):
    check_version(row,body.expected_version)
    admission=db.scalar(select(Admission).where(Admission.student_id==row.id,Admission.status=='approved'))
    if not admission:raise HTTPException(409,'No linked approved admission is available for safe reconciliation')
    source={'phone':admission.phone}
    if admission.enrolled_at:source['admission_date']=admission.enrolled_at.date()
    cycle=db.get(AdmissionCycle,admission.cycle_id) if admission.cycle_id else None
    if cycle:source['batch']=cycle.code
    changed=[]
    for key,value in source.items():
        if getattr(row,key) is None and value is not None:setattr(row,key,value);changed.append(key)
    if changed:
        touched(row,actor);audit(db,row,actor,'legacy_reconciled',changed,body.reason);commit(db)
    return profile(db,row)


def csv_export(db,actor,**filters):
    query=query_students(**filters).order_by(Student.id)
    total=db.scalar(select(func.count()).select_from(query.subquery()))
    if total>1000:raise HTTPException(422,'Export is limited to 1000 students; narrow the filters first')
    output=io.StringIO(newline='');writer=csv.writer(output)
    writer.writerow(['Enrollment','Name','Email','Programme','Semester','Academic year','Batch','Section','Roll','Enrollment status','Document status'])
    def safe(value):
        text='' if value is None else str(value)
        # Also block formulas after whitespace/control prefixes in spreadsheet apps.
        if text.lstrip().startswith(('=','+','-','@')) or text.startswith(('\t','\r','\n')):text="'"+text
        return text
    for row,user,programme in db.execute(query):
        writer.writerow([safe(value) for value in (row.enrollment_no,user.name,user.email,programme.code,row.semester,row.academic_year,row.batch,row.section,row.roll_number,row.enrollment_status,row.document_status)])
    audit(db,None,actor,'csv_export',['enrollment_no','name','email','programme','semester','academic_year','batch','section','roll_number','enrollment_status','document_status'],f'Exported {total} student rows')
    commit(db)
    return output.getvalue()
