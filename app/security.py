"""Existing cookie authentication plus database-backed limits and safe input helpers."""
import hashlib
import os
import re
import secrets
from datetime import timedelta
from urllib.parse import urlsplit
from fastapi import Depends,HTTPException,Request
from pwdlib import PasswordHash
from sqlalchemy import select,func
from .database import get_db
from .models import Session,RateBucket,NumberSequence,utcnow
passwords=PasswordHash.recommended()
DUMMY_HASH=passwords.hash(secrets.token_urlsafe(32))
COOKIE='nexora_session'

def hash_token(value):return hashlib.sha256(value.encode()).hexdigest()

def ensure_row(db,model,values):
    dialect=db.get_bind().dialect.name
    if dialect=='mysql':
        from sqlalchemy.dialects.mysql import insert
        primary=list(model.__table__.primary_key)[0]
        statement=insert(model).values(**values)
        db.execute(statement.on_duplicate_key_update({primary.name:primary}))
    elif dialect=='sqlite':
        from sqlalchemy.dialects.sqlite import insert
        db.execute(insert(model).values(**values).on_conflict_do_nothing())
    else:raise RuntimeError('Unsupported database for concurrency-safe insert')

def next_number(db,name):
    if db.get_bind().dialect.name=='mysql':
        from sqlalchemy.dialects.mysql import insert
        statement=insert(NumberSequence).values(name=name,value=func.last_insert_id(1))
        db.execute(statement.on_duplicate_key_update(value=func.last_insert_id(NumberSequence.value+1)))
        return int(db.scalar(select(func.last_insert_id())))
    from sqlalchemy.dialects.sqlite import insert
    statement=insert(NumberSequence).values(name=name,value=1)
    return int(db.scalar(statement.on_conflict_do_update(index_elements=[NumberSequence.name],set_={'value':NumberSequence.value+1}).returning(NumberSequence.value)))

def normalize_phone(value):
    value=value.strip()
    if not re.fullmatch(r'\+?[0-9 ()-]+',value):raise ValueError('Enter a valid mobile number')
    digits=re.sub(r'[^0-9]','',value)
    if len(digits)==10:return '+91'+digits
    if len(digits)==12 and digits.startswith('91'):return '+'+digits
    if value.startswith('+') and 8<=len(digits)<=15:return '+'+digits
    raise ValueError('Enter a 10-digit mobile number or an international number with country code')

def guard_origin(request):
    origin=request.headers.get('origin')
    from .settings import production
    allowed={os.getenv('PUBLIC_BASE_URL','http://127.0.0.1:8002').rstrip('/')}
    if not production():allowed.add(str(request.base_url).rstrip('/'))
    if request.headers.get('sec-fetch-site')=='cross-site' or (origin and origin.rstrip('/') not in allowed):
        raise HTTPException(403,'Request origin is not permitted')

def rate_limit(db,scope,identity,maximum,seconds):
    now=utcnow();key=hash_token(scope+':'+identity)
    ensure_row(db,RateBucket,{'key':key,'count':0,'expires_at':now+timedelta(seconds=seconds)})
    row=db.scalar(select(RateBucket).where(RateBucket.key==key).with_for_update().execution_options(populate_existing=True))
    if row.expires_at<=now:row.count=0;row.expires_at=now+timedelta(seconds=seconds)
    if row.count>=maximum:
        retry=max(1,int((row.expires_at-now).total_seconds()));db.commit()
        raise HTTPException(429,'Too many requests. Please try again later.',headers={'Retry-After':str(retry)})
    row.count+=1;db.commit()

def public_limit(scope,default=20,seconds=3600):
    def dependency(request:Request,db=Depends(get_db)):
        guard_origin(request)
        from .deployment_security import client_identity
        rate_limit(db,scope,client_identity(request),int(os.getenv(scope.upper()+'_RATE_LIMIT',str(default))),seconds)
        rate_limit(db,scope+'_global','site',int(os.getenv(scope.upper()+'_GLOBAL_RATE_LIMIT',str(default*10))),seconds)
    return dependency

def current_auth(request:Request,db=Depends(get_db)):
    token=request.cookies.get(COOKIE)
    session=db.scalar(select(Session).where(Session.token_hash==hash_token(token))) if token else None
    if not session or session.expires_at<=utcnow() or not session.user.active or session.user.account_status!='ACTIVE':
        raise HTTPException(401,'Please sign in')
    if request.method not in ('GET','HEAD','OPTIONS'):
        guard_origin(request)
        if not secrets.compare_digest(request.headers.get('X-CSRF-Token',''),session.csrf_token):raise HTTPException(403,'Invalid CSRF token')
    return session.user,session

def require_role(role):
    def dependency(auth=Depends(current_auth)):
        if auth[0].role!=role:raise HTTPException(403,'Access denied')
        return auth[0]
    return dependency

def validate_new_password(value):
    if not 12<=len(value)<=128 or not re.search('[A-Za-z]',value) or not re.search('[0-9]',value):
        raise ValueError('Use 12–128 characters, including letters and numbers')
    return value
