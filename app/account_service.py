"""Token issuance is part of the calling transaction; no delivery occurs here."""
import os
import secrets
from datetime import timedelta
from sqlalchemy import select,update
from .models import AccountToken,User,Student,Session,utcnow
from .security import hash_token
from . import mail_service

def issue_token(db,user,purpose):
    now=utcnow()
    db.execute(update(AccountToken).where(AccountToken.user_id==user.id,AccountToken.purpose==purpose,AccountToken.used_at.is_(None)).values(used_at=now))
    raw=secrets.token_urlsafe(48)
    duration=timedelta(hours=int(os.getenv('ACTIVATION_HOURS','24'))) if purpose=='activation' else timedelta(minutes=int(os.getenv('RESET_MINUTES','30')))
    token=AccountToken(user_id=user.id,purpose=purpose,token_hash=hash_token(raw),expires_at=now+duration)
    db.add(token);db.flush()
    # Fragment prevents token inclusion in web access logs and Referer headers.
    url=mail_service.base_url()+('/activate' if purpose=='activation' else '/reset-password')+'#token='+raw
    return token,url

def queue_activation(db,user,student,application,programme,template='admission_approved',event_key=None):
    token,url=issue_token(db,user,'activation')
    mail_service.queue(db,event_key or f'admission:{application.id}:approved',user.email,template,{'name':user.name,'programme':programme.name,'reference':application.reference,'student_id':student.enrollment_no,'email':user.email,'link':url,'expiry_hours':int(os.getenv('ACTIVATION_HOURS','24'))})
    return token

def revoke_sessions(db,user_id):
    db.execute(update(Session).where(Session.user_id==user_id).values(expires_at=utcnow()))
