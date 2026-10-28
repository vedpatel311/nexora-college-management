"""Public application and protected admission management; reuse original route contracts."""
import os
from datetime import datetime,timedelta,date
from typing import Literal
from fastapi import APIRouter,Depends,HTTPException,Request,Query
from pydantic import BaseModel,ConfigDict,EmailStr,Field,model_validator,field_validator
from sqlalchemy import select,func,or_,update
from .database import get_db
from .models import (Admission,AdmissionCycle,AdmissionHistory,Enrollment,PublicCourse,Programme,Student,User,EmailOutbox,AccountToken,utcnow)
from .security import require_role,public_limit,normalize_phone,rate_limit
from . import admission_service as service
from .account_service import queue_activation
router=APIRouter(prefix='/api')
admin=require_role('admin')

class ApplicationBody(BaseModel):
    model_config=ConfigDict(str_strip_whitespace=True)
    name:str=Field(min_length=2,max_length=120)
    email:EmailStr=Field(max_length=255)
    phone:str=Field(min_length=7,max_length=30)
    programme_id:int|None=Field(default=None,gt=0)
    course_id:int|None=Field(default=None,gt=0)
    @field_validator('phone')
    @classmethod
    def phone_value(cls,value):return normalize_phone(value)
    @model_validator(mode='after')
    def choice(self):
        if not self.course_id and not self.programme_id:raise ValueError('Select a programme')
        return self

class ReviewBody(BaseModel):
    decision:Literal['approved','rejected']
    note:str=Field(default='',max_length=1000)
    applicant_message:str|None=Field(default=None,max_length=1000)
    @field_validator('decision',mode='before')
    @classmethod
    def lower(cls,value):return value.lower() if isinstance(value,str) else value

@router.get('/programmes')
def programmes(db=Depends(get_db)):
    return [{'id':p.id,'name':p.name,'semesters':p.semesters} for p in db.scalars(select(Programme).order_by(Programme.name))]

@router.post('/admissions',status_code=201,dependencies=[Depends(public_limit('admission',20))])
def apply(body:ApplicationBody,request:Request,db=Depends(get_db)):
    key=request.headers.get('Idempotency-Key','')
    if len(key)>128:raise HTTPException(422,'Invalid submission key')
    return service.submit(db,body,key)

@router.get('/admissions/options')
def options(db=Depends(get_db)):
    try:cycle=service.active_cycle(db)
    except HTTPException:return {'open':False,'cycle':None,'programmes':[]}
    rows=db.scalars(select(PublicCourse).where(PublicCourse.accepts_applications==True,PublicCourse.slug.in_(service.COURSES)).order_by(PublicCourse.id)).all()
    return {'open':True,'cycle':{'code':cycle.code,'name':cycle.name},'programmes':[{'id':p.id,'slug':p.slug,'code':p.code,'name':p.name} for p in rows]}

def serialize(row,db):
    data={k:getattr(row,k) for k in ('id','reference','name','email','phone','programme_id','status','created_at','review_note','reviewed_by','reviewed_at','student_id','enrolled_by','enrolled_at','public_course_id','cycle_id')}
    course=db.get(PublicCourse,row.public_course_id) if row.public_course_id else None
    programme=db.get(Programme,row.programme_id) if row.programme_id else None
    student=db.get(Student,row.student_id) if row.student_id else None
    cycle=db.get(AdmissionCycle,row.cycle_id) if row.cycle_id else None
    data.update(course_code=course.code if course else None,programme=course.name if course else programme.name if programme else None,student_number=student.enrollment_no if student else None,cycle=cycle.code if cycle else None)
    return data

@router.get('/admin/admissions')
def applications(user=Depends(admin),db=Depends(get_db)):
    return [serialize(row,db) for row in db.scalars(select(Admission).order_by(Admission.created_at.desc()).limit(200))]

@router.get('/admin/admissions/search')
def search(q:str=Query(default='',max_length=120),status:str=Query(default='',max_length=16),course_id:int|None=None,cycle_id:int|None=None,from_date:date|None=None,to_date:date|None=None,page:int=Query(default=1,ge=1),per_page:int=Query(default=20,ge=1,le=100),user=Depends(admin),db=Depends(get_db)):
    query=select(Admission)
    if q:
        term='%'+q.replace('\\','\\\\').replace('%','\\%').replace('_','\\_')+'%'
        student_ids=select(Student.id).where(Student.enrollment_no.ilike(term,escape='\\'))
        query=query.where(or_(Admission.name.ilike(term,escape='\\'),Admission.email.ilike(term,escape='\\'),Admission.reference.ilike(term,escape='\\'),Admission.student_id.in_(student_ids)))
    if status:
        if status.lower() not in ('pending','approved','rejected'):raise HTTPException(422,'Invalid admission status')
        query=query.where(Admission.status==status.lower())
    if course_id:query=query.where(Admission.public_course_id==course_id)
    if cycle_id:query=query.where(Admission.cycle_id==cycle_id)
    if from_date:query=query.where(Admission.created_at>=datetime.combine(from_date,datetime.min.time()))
    if to_date:query=query.where(Admission.created_at<datetime.combine(to_date+timedelta(days=1),datetime.min.time()))
    total=db.scalar(select(func.count()).select_from(query.subquery()))
    counts=dict(db.execute(select(Admission.status,func.count()).group_by(Admission.status)).all())
    rows=db.scalars(query.order_by(Admission.created_at.desc(),Admission.id.desc()).offset((page-1)*per_page).limit(per_page)).all()
    return {'items':[serialize(row,db) for row in rows],'total':total,'page':page,'per_page':per_page,'counts':{'total':sum(counts.values()),'pending':counts.get('pending',0),'approved':counts.get('approved',0),'rejected':counts.get('rejected',0)}}

@router.get('/admin/admissions/{application_id}')
def detail(application_id:int,user=Depends(admin),db=Depends(get_db)):
    row=db.get(Admission,application_id)
    if not row:raise HTTPException(404,'Application not found')
    data=serialize(row,db)
    data['history']=[{k:getattr(h,k) for k in ('previous_status','new_status','admin_id','reason','applicant_message','created_at')} for h in db.scalars(select(AdmissionHistory).where(AdmissionHistory.admission_id==row.id).order_by(AdmissionHistory.id))]
    data['emails']=[{'id':m.id,'template':m.template,'status':m.status,'attempts':m.attempts,'delivery_mode':m.delivery_mode,'last_error':m.last_error,'sent_at':m.sent_at} for m in db.scalars(select(EmailOutbox).where(EmailOutbox.event_key.like(f'admission:{row.id}:%')).order_by(EmailOutbox.id))]
    if row.student_id:
        student=db.get(Student,row.student_id);account=db.get(User,student.user_id)
        data['account_status']=account.account_status
    return data

@router.post('/admin/admissions/{application_id}/review')
def review(application_id:int,body:ReviewBody,user=Depends(admin),db=Depends(get_db)):
    return service.decision(db,application_id,body,user)

@router.post('/admin/admissions/{application_id}/enroll')
def legacy_enroll(application_id:int,user=Depends(admin),db=Depends(get_db)):
    # Compatibility route: manual passwords/IDs are no longer accepted or used.
    row=db.scalar(select(Admission).where(Admission.id==application_id).with_for_update())
    if not row:raise HTTPException(404,'Application not found')
    if row.status!='approved' or row.student_id:raise HTTPException(409,'Enrollment is created automatically on approval; this application is not eligible')
    return service.finish_decision(db,row,ReviewBody(decision='approved',note='Secure enrollment of a legacy approved application'),user,legacy=True)

@router.post('/admin/admissions/{application_id}/resend-activation')
def resend(application_id:int,user=Depends(admin),db=Depends(get_db)):
    rate_limit(db,'activation_resend_admin',str(user.id),10,3600)
    row=db.scalar(select(Admission).where(Admission.id==application_id).with_for_update())
    if not row or not row.student_id:raise HTTPException(404,'Enrolled application not found')
    student=db.get(Student,row.student_id);account=db.scalar(select(User).where(User.id==student.user_id).with_for_update())
    if account.account_status!='PENDING_ACTIVATION':raise HTTPException(409,'Account is already active')
    if db.scalar(select(AccountToken.id).where(AccountToken.user_id==account.id,AccountToken.purpose=='activation',AccountToken.created_at>utcnow()-timedelta(minutes=5))):raise HTTPException(429,'Please wait five minutes before resending activation')
    token=queue_activation(db,account,student,row,db.get(Programme,student.programme_id),template='activation_resend',event_key=f'admission:{row.id}:activation:{__import__("secrets").token_hex(8)}')
    db.commit();return {'queued':True}

class CycleBody(BaseModel):
    code:str=Field(pattern=r'^[0-9]{4}(?:-[A-Za-z0-9]{1,8})?$',max_length=13)
    name:str=Field(min_length=3,max_length=120)
    active:bool=True
@router.get('/admin/admission-cycles')
def cycles(user=Depends(admin),db=Depends(get_db)):
    return [{'id':c.id,'code':c.code,'name':c.name,'active':c.active} for c in db.scalars(select(AdmissionCycle).order_by(AdmissionCycle.id.desc()))]
@router.post('/admin/admission-cycles',status_code=201)
def create_cycle(body:CycleBody,user=Depends(admin),db=Depends(get_db)):
    if db.scalar(select(AdmissionCycle.id).where(AdmissionCycle.code==body.code)):raise HTTPException(409,'Cycle code already exists')
    from .security import next_number
    next_number(db,'cycle-configuration')
    if body.active:db.execute(update(AdmissionCycle).values(active=False))
    row=AdmissionCycle(**body.model_dump());db.add(row);db.commit();return {'id':row.id}

@router.post('/admin/admission-cycles/{cycle_id}/activate')
def activate_cycle(cycle_id:int,user=Depends(admin),db=Depends(get_db)):
    from .security import next_number
    next_number(db,'cycle-configuration')
    row=db.get(AdmissionCycle,cycle_id)
    if not row:raise HTTPException(404,'Admission cycle not found')
    db.execute(update(AdmissionCycle).values(active=False));row.active=True;db.commit()
    return {'active':True}
