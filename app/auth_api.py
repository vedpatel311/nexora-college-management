"""One authentication system for email/Student ID login, activation and reset."""
import os
import secrets
from datetime import timedelta
from pathlib import Path
from fastapi import APIRouter,Depends,HTTPException,Request,Response
from fastapi.responses import FileResponse
from pydantic import BaseModel,Field,EmailStr,field_validator,model_validator
from sqlalchemy import select
from .database import get_db
from .models import User,Student,Session,AccountToken,utcnow
from .security import passwords,hash_token,COOKIE,public_limit,guard_origin,rate_limit,validate_new_password,DUMMY_HASH
from .account_service import issue_token,revoke_sessions
from . import mail_service
from typing import Literal
router=APIRouter()
ROOT=Path(__file__).resolve().parent.parent

class LoginBody(BaseModel):
    email:str|None=Field(default=None,max_length=255)
    username:str|None=Field(default=None,max_length=255)
    password:str=Field(max_length=128)
    role:Literal['admin','faculty','student']|None=None
    @model_validator(mode='after')
    def identity(self):
        if not (self.email or self.username):raise ValueError('Enter your email or Student ID')
        if self.email and self.username and self.email.strip().lower()!=self.username.strip().lower():raise ValueError('Provide one login identity')
        return self

@router.post('/api/auth/login',dependencies=[Depends(public_limit('login',30,60))])
def login(body:LoginBody,response:Response,request:Request,db=Depends(get_db)):
    identity=(body.username or body.email).strip().lower()
    rate_limit(db,'login_account',identity,20,300)
    user=db.scalar(select(User).where(User.email==identity))
    if user is None:
        user=db.scalar(select(User).join(Student,Student.user_id==User.id).where(Student.enrollment_no==identity.upper()))
    try:valid=passwords.verify(body.password,user.password_hash if user else DUMMY_HASH)
    except Exception:valid=False
    if not user or not valid or not user.active or user.account_status!='ACTIVE' or (body.role and user.role!=body.role):raise HTTPException(401,'Invalid email, Student ID or password')
    token=secrets.token_urlsafe(48);csrf=secrets.token_hex(32)
    db.add(Session(token_hash=hash_token(token),user_id=user.id,csrf_token=csrf,expires_at=utcnow()+timedelta(hours=8)));db.commit()
    response.set_cookie(COOKIE,token,httponly=True,secure=os.getenv('SESSION_SECURE','false').lower()=='true',samesite='lax',max_age=28800,path='/')
    return {'name':user.name,'role':user.role,'csrf_token':csrf}

class SetupBody(BaseModel):
    token:str=Field(min_length=32,max_length=128)
    password:str=Field(min_length=12,max_length=128)
    confirm_password:str=Field(min_length=12,max_length=128)
    @field_validator('password')
    @classmethod
    def strong(cls,value):return validate_new_password(value)
    @model_validator(mode='after')
    def match(self):
        if self.password!=self.confirm_password:raise ValueError('Passwords do not match')
        return self

def consume(db,body,purpose):
    token=db.scalar(select(AccountToken).where(AccountToken.token_hash==hash_token(body.token),AccountToken.purpose==purpose).with_for_update())
    if not token or token.used_at or token.expires_at<=utcnow():raise HTTPException(400,'This link is invalid or expired. Request a new link.')
    user=db.scalar(select(User).where(User.id==token.user_id).with_for_update())
    if not user or (purpose=='activation' and user.account_status!='PENDING_ACTIVATION') or (purpose=='reset' and (not user.active or user.account_status!='ACTIVE')):raise HTTPException(400,'This link is invalid or expired. Request a new link.')
    user.password_hash=passwords.hash(body.password)
    if purpose=='activation':user.active=True;user.account_status='ACTIVE'
    token.used_at=utcnow();revoke_sessions(db,user.id)
    # Invalidate all other unconsumed links after a successful password change.
    from sqlalchemy import update
    db.execute(update(AccountToken).where(AccountToken.user_id==user.id,AccountToken.used_at.is_(None)).values(used_at=utcnow()))
    db.commit()
    return {'ok':True,'login_url':'/login'}

@router.post('/api/auth/activate',dependencies=[Depends(public_limit('activation',15,900))])
def activate(body:SetupBody,db=Depends(get_db)):return consume(db,body,'activation')

class ResetRequest(BaseModel):
    email:str=Field(max_length=255)
    @field_validator('email')
    @classmethod
    def normalize(cls,value):
        from email_validator import validate_email,EmailNotValidError
        try:return validate_email(value,check_deliverability=False,test_environment=True).normalized
        except EmailNotValidError as exc:raise ValueError('Invalid email address') from exc
@router.post('/api/auth/forgot-password',dependencies=[Depends(public_limit('forgot_password',5,900))])
def forgot(body:ResetRequest,db=Depends(get_db)):
    email=str(body.email).lower()
    passwords.verify('constant-reset-timing-check',DUMMY_HASH)
    user=db.scalar(select(User).where(User.email==email,User.active==True,User.account_status=='ACTIVE').with_for_update())
    if user:
        # Requests within five minutes reuse the already-queued notice.
        recent=db.scalar(select(AccountToken.id).where(AccountToken.user_id==user.id,AccountToken.purpose=='reset',AccountToken.created_at>utcnow()-timedelta(minutes=5),AccountToken.used_at.is_(None)))
        if not recent:
            token,url=issue_token(db,user,'reset')
            mail_service.queue(db,f'user:{user.id}:reset:{token.id}',user.email,'password_reset',{'name':user.name,'link':url,'expiry_minutes':int(os.getenv('RESET_MINUTES','30'))})
            db.commit()
    return {'ok':True,'message':'If an eligible account exists, password reset instructions will be emailed.'}

@router.post('/api/auth/reset-password',dependencies=[Depends(public_limit('password_reset',15,900))])
def reset(body:SetupBody,db=Depends(get_db)):return consume(db,body,'reset')

@router.get('/activate',include_in_schema=False)
@router.get('/reset-password',include_in_schema=False)
@router.get('/forgot-password',include_in_schema=False)
def account_page():return FileResponse(ROOT/'frontend/account.html',headers={'Referrer-Policy':'no-referrer','Cache-Control':'no-store'})
