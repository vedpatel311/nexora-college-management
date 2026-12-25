"""Transactional application/decision/enrollment workflow. Never sends email inline."""
import json
import secrets
from datetime import datetime
from sqlalchemy import select,func,and_
from sqlalchemy.exc import IntegrityError
from fastapi import HTTPException
from .models import (Admission,AdmissionCycle,AdmissionHistory,Enrollment,PublicCourse,Programme,User,Student,utcnow)
from .security import hash_token,next_number,passwords
from .account_service import queue_activation
from . import mail_service

COURSES=('bca','mca','bsc-it','msc-it')

def active_cycle(db):
    now=utcnow()
    rows=db.scalars(select(AdmissionCycle).where(AdmissionCycle.active==True)).all()
    rows=[c for c in rows if (not c.opens_at or c.opens_at<=now) and (not c.closes_at or now<=c.closes_at)]
    if len(rows)!=1:raise HTTPException(409,'Applications are not open for an admission cycle')
    return rows[0]

def application_response(row,replay=False):
    # Submission receipts do not expose later admission decisions publicly.
    return {'reference':row.reference,'received':True,'replayed':replay}

def submit(db,body,key):
    email=str(body.email).lower()
    fingerprint=hash_token(json.dumps({'name':body.name,'email':email,'phone':body.phone,'course':body.course_id,'programme':body.programme_id},sort_keys=True))
    key_hash=hash_token(key) if key else None
    prior=db.scalar(select(Admission).where(Admission.submission_key==key_hash)) if key_hash else None
    if prior:
        if prior.request_fingerprint!=fingerprint:raise HTTPException(409,'This submission key was already used for different information')
        return application_response(prior,True)
    cycle=active_cycle(db)
    course=db.get(PublicCourse,body.course_id) if body.course_id else None
    if body.course_id and (not course or course.slug not in COURSES or not course.accepts_applications):raise HTTPException(422,'Select a programme currently accepting applications')
    programme_id=body.programme_id
    if not body.course_id and programme_id:
        # Preserve the original programme_id contract without allowing it to
        # bypass the public course's application switch.
        linked=db.scalar(select(PublicCourse).where(PublicCourse.programme_id==programme_id,PublicCourse.slug.in_(COURSES)))
        if linked and not linked.accepts_applications:raise HTTPException(422,'Select a programme currently accepting applications')
    if course:
        if programme_id and programme_id!=course.programme_id:raise HTTPException(422,'Course and programme do not match')
        programme_id=course.programme_id
    if programme_id and not db.get(Programme,programme_id):raise HTTPException(422,'Select an available programme')
    prior=db.scalar(select(Admission).where(Admission.email==email,Admission.cycle_id==cycle.id))
    if prior:
        if prior.request_fingerprint==fingerprint:return application_response(prior,True)
        raise HTTPException(409,'An application is already recorded for this email and admission cycle. Contact admissions to request a correction.')
    number=next_number(db,'application:'+cycle.code)
    reference=f'NEX-APP-{cycle.code}-{number:05d}'
    while db.scalar(select(Admission.id).where(Admission.reference==reference)):
        reference=f"NEX-APP-{cycle.code}-{next_number(db,'application:'+cycle.code):05d}"
    row=Admission(reference=reference,name=body.name,email=email,phone=body.phone,programme_id=programme_id,public_course_id=body.course_id,cycle_id=cycle.id,submission_key=key_hash,request_fingerprint=fingerprint,status='pending')
    try:
        db.add(row);db.flush()
        db.add(AdmissionHistory(admission_id=row.id,reference=row.reference,previous_status=None,new_status='pending',reason='Application submitted'))
        programme_name=course.name if course else db.get(Programme,programme_id).name
        data={'name':row.name,'programme':programme_name,'reference':row.reference,'submitted':row.created_at.isoformat(timespec='seconds'),'link':mail_service.base_url()+f'/portal/admin/admissions?application={row.id}'}
        mail_service.notify(db,f'admission:{row.id}:created','admission',row.id,'New admission application')
        mail_service.queue(db,f'admission:{row.id}:ack',row.email,'application_received',{k:v for k,v in data.items() if k!='link'})
        mail_service.queue(db,f'admission:{row.id}:admin',mail_service.config().admin,'admin_application',data)
        db.commit()
    except IntegrityError:
        db.rollback()
        prior=db.scalar(select(Admission).where(Admission.email==email,Admission.cycle_id==cycle.id))
        if prior and prior.request_fingerprint==fingerprint:return application_response(prior,True)
        raise HTTPException(409,'Conflicting application. No duplicate application was created.')
    return application_response(row)

def student_identifier(db,cycle):
    year=cycle.code[:4]
    while True:
        candidate=f"NEX{year}{next_number(db,'student:'+year):04d}"
        if not db.scalar(select(Student.id).where(Student.enrollment_no==candidate)):return candidate

def decision(db,application_id,body,admin):
    row=db.scalar(select(Admission).where(Admission.id==application_id).with_for_update().execution_options(populate_existing=True))
    if row is None:raise HTTPException(404,'Application not found')
    if row.status==body.decision:
        if row.status=='approved' and row.student_id is None:
            raise HTTPException(409,'Legacy approval requires secure enrollment using the enrollment action')
        student=db.scalar(select(Student).where(Student.id==row.student_id).with_for_update()) if row.student_id else None
        return {'status':row.status,'student_id':student.enrollment_no if student else None,'already_processed':True}
    if row.status!='pending':raise HTTPException(409,'This application has already received a final decision')
    return finish_decision(db,row,body,admin)

def finish_decision(db,row,body,admin,legacy=False):
    previous=row.status
    try:
        if body.decision=='approved':
            if not row.cycle_id:raise HTTPException(409,'Assign an admission cycle before enrollment')
            cycle=db.get(AdmissionCycle,row.cycle_id)
            if row.programme_id is None and row.public_course_id:
                course=db.get(PublicCourse,row.public_course_id);row.programme_id=course.programme_id if course else None
            programme=db.get(Programme,row.programme_id) if row.programme_id else None
            if not programme:raise HTTPException(409,'Link this course to a configured academic programme before approval')
            if db.scalar(select(User.id).where(User.email==row.email)):raise HTTPException(409,'This email already belongs to an account. Resolve the identity conflict; the existing account was not changed.')
            user=User(name=row.name,email=row.email,role='student',active=False,account_status='PENDING_ACTIVATION',password_hash=passwords.hash(secrets.token_urlsafe(48)))
            db.add(user);db.flush()
            student=Student(user_id=user.id,programme_id=programme.id,enrollment_no=student_identifier(db,cycle),semester=1)
            from .student_service import new_student_metadata,audit
            new_student_metadata(student,row,admin,cycle)
            db.add(student);db.flush()
            audit(db,student,admin,'admission_enrolled',['admission_link','programme_id','semester','enrollment_no'])
            db.add(Enrollment(admission_id=row.id,student_id=student.id,programme_id=programme.id,cycle_id=cycle.id,enrolled_by=admin.id))
            row.student_id,row.enrolled_by,row.enrolled_at=student.id,admin.id,utcnow()
            queue_activation(db,user,student,row,programme)
        else:
            course=db.get(PublicCourse,row.public_course_id) if row.public_course_id else None
            programme=db.get(Programme,row.programme_id) if row.programme_id else None
            mail_service.queue(db,f'admission:{row.id}:rejected',row.email,'admission_rejected',{'name':row.name,'reference':row.reference,'programme':course.name if course else programme.name if programme else 'your selected programme','applicant_message':body.applicant_message})
        row.status,row.reviewed_by,row.reviewed_at,row.review_note=body.decision,admin.id,utcnow(),body.note or None
        db.add(AdmissionHistory(admission_id=row.id,reference=row.reference,previous_status=previous,new_status=row.status,admin_id=admin.id,reason=body.note or None,applicant_message=body.applicant_message))
        db.commit()
        return {'status':row.status,'student_id':student.enrollment_no if body.decision=='approved' else None,'already_processed':False}
    except IntegrityError:
        db.rollback();raise HTTPException(409,'Account or enrollment conflict. Related changes were rolled back.')
    except HTTPException:
        db.rollback();raise
