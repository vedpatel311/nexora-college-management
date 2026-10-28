"""Contact inquiries share the durable notification/outbox infrastructure, never enrollment."""
import json
from datetime import datetime,date,timedelta
from fastapi import APIRouter,Depends,HTTPException,Query
from pydantic import BaseModel,ConfigDict,EmailStr,Field,field_validator
from sqlalchemy import select,func,or_
from sqlalchemy.exc import IntegrityError
from .models import Enquiry,InquiryHistory,utcnow
from .database import get_db
from .security import require_role,hash_token,next_number,normalize_phone
from . import mail_service
router=APIRouter(prefix='/api/admin/enquiries')
admin=require_role('admin')
class EnquiryBody(BaseModel):
    model_config=ConfigDict(str_strip_whitespace=True)
    name:str=Field(min_length=2,max_length=120)
    email:EmailStr=Field(max_length=255)
    phone:str|None=Field(default=None,max_length=30)
    subject:str|None=Field(default=None,min_length=3,max_length=160)
    message:str=Field(min_length=10,max_length=3000)
    @field_validator('phone',mode='before')
    @classmethod
    def phone_value(cls,value):return normalize_phone(value) if value and value.strip() else None
    @field_validator('subject',mode='before')
    @classmethod
    def optional_subject(cls,value):return value.strip() or None if isinstance(value,str) else value

def serialize(row):return {k:getattr(row,k) for k in ('id','reference','name','email','phone','subject','message','status','created_at','reviewed_at','reviewed_by','review_note')}

def submit(db,body,key):
    values=body.model_dump();values['email']=str(body.email).lower()
    fingerprint=hash_token(json.dumps(values,sort_keys=True));key_hash=hash_token(key) if key else None
    if key_hash:
        prior=db.scalar(select(Enquiry).where(Enquiry.submission_key==key_hash))
        if prior:
            if prior.request_fingerprint!=fingerprint:raise HTTPException(409,'Submission key already used for different information')
            return {'reference':prior.reference}
    year=str(utcnow().year)
    reference=f"NEX-INQ-{year}-{next_number(db,'inquiry:'+year):05d}"
    row=Enquiry(**values,reference=reference,submission_key=key_hash,request_fingerprint=fingerprint)
    try:
        db.add(row);db.flush()
        db.add(InquiryHistory(enquiry_id=row.id,previous_status=None,new_status='open',note='Inquiry submitted'))
        data={'name':row.name,'reference':row.reference,'subject':row.subject,'submitted':row.created_at.isoformat(timespec='seconds')}
        mail_service.notify(db,f'inquiry:{row.id}:created','inquiry',row.id,'New contact inquiry')
        mail_service.queue(db,f'inquiry:{row.id}:ack',row.email,'inquiry_received',data)
        mail_service.queue(db,f'inquiry:{row.id}:admin',mail_service.config().admin,'admin_inquiry',{**data,'link':mail_service.base_url()+f'/portal/admin/enquiries?inquiry={row.id}'})
        db.commit()
    except IntegrityError:
        db.rollback()
        prior=db.scalar(select(Enquiry).where(Enquiry.submission_key==key_hash)) if key_hash else None
        if prior and prior.request_fingerprint==fingerprint:return {'reference':prior.reference}
        raise HTTPException(409,'Conflicting inquiry; no duplicate record was created')
    return {'reference':row.reference}

class StatusBody(BaseModel):
    status:str=Field(pattern=r'^(open|in_progress|resolved)$')
    note:str=Field(default='',max_length=1000)

def transition(db,enquiry_id,body,user):
    row=db.scalar(select(Enquiry).where(Enquiry.id==enquiry_id).with_for_update().execution_options(populate_existing=True))
    if not row:raise HTTPException(404,'Inquiry not found')
    if row.status!=body.status or (body.note.strip() and body.note.strip()!=row.review_note):
        db.add(InquiryHistory(enquiry_id=row.id,previous_status=row.status,new_status=body.status,admin_id=user.id,note=body.note.strip() or None))
        row.status=body.status;row.reviewed_by=user.id;row.reviewed_at=utcnow()
        if body.note.strip():row.review_note=body.note.strip()
        db.commit()
    return {'id':row.id,'status':row.status,'reviewed_at':row.reviewed_at}

@router.get('/search')
def search(q:str=Query(default='',max_length=120),status:str='',from_date:date|None=None,to_date:date|None=None,page:int=Query(default=1,ge=1),per_page:int=Query(default=20,ge=1,le=100),user=Depends(admin),db=Depends(get_db)):
    query=select(Enquiry)
    if q:
        term='%'+q.replace('\\','\\\\').replace('%','\\%').replace('_','\\_')+'%'
        query=query.where(or_(Enquiry.name.ilike(term,escape='\\'),Enquiry.email.ilike(term,escape='\\'),Enquiry.reference.ilike(term,escape='\\'),Enquiry.subject.ilike(term,escape='\\')))
    if status:
        if status not in ('open','in_progress','resolved'):raise HTTPException(422,'Invalid inquiry status')
        query=query.where(Enquiry.status==status)
    if from_date:query=query.where(Enquiry.created_at>=datetime.combine(from_date,datetime.min.time()))
    if to_date:query=query.where(Enquiry.created_at<datetime.combine(to_date+timedelta(days=1),datetime.min.time()))
    total=db.scalar(select(func.count()).select_from(query.subquery()))
    rows=db.scalars(query.order_by(Enquiry.id.desc()).offset((page-1)*per_page).limit(per_page)).all()
    return {'items':[serialize(r) for r in rows],'total':total,'page':page,'per_page':per_page}

@router.get('/{enquiry_id}')
def detail(enquiry_id:int,user=Depends(admin),db=Depends(get_db)):
    row=db.get(Enquiry,enquiry_id)
    if not row:raise HTTPException(404,'Inquiry not found')
    data=serialize(row)
    data['history']=[{k:getattr(h,k) for k in ('previous_status','new_status','admin_id','note','created_at')} for h in db.scalars(select(InquiryHistory).where(InquiryHistory.enquiry_id==row.id).order_by(InquiryHistory.id))]
    from .models import EmailOutbox
    data['emails']=[{'id':m.id,'template':m.template,'status':m.status,'attempts':m.attempts,'delivery_mode':m.delivery_mode} for m in db.scalars(select(EmailOutbox).where(EmailOutbox.event_key.like(f'inquiry:{row.id}:%')))]
    return data

@router.post('/{enquiry_id}/status')
def update_status(enquiry_id:int,body:StatusBody,user=Depends(admin),db=Depends(get_db)):return transition(db,enquiry_id,body,user)
