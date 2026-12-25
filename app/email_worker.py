"""Durable local worker: python -m app.email_worker --once (or continuous polling)."""
import argparse
import os
import secrets
import smtplib
import time
from datetime import timedelta
from types import SimpleNamespace
from sqlalchemy import select,or_,and_,update,func
from .database import SessionLocal
from .models import EmailOutbox,utcnow
from . import mail_service

def claim(factory=SessionLocal):
    now=utcnow();lease=now-timedelta(seconds=int(os.getenv('EMAIL_LEASE_SECONDS','300')))
    # MySQL rounds DATETIME up to a whole second, so a just-queued email can look
    # like a future one and wait for the next visitor.
    due=now+timedelta(seconds=1)
    with factory.begin() as db:
        # TiDB accepts SKIP LOCKED but silently takes no lock, which would send
        # duplicates; there, wait for the other short claim instead.
        tidb=db.get_bind().dialect.name=='mysql' and 'tidb' in str(db.scalar(select(func.version()))).lower()
        row=db.scalar(select(EmailOutbox).where(or_(and_(EmailOutbox.status=='QUEUED',EmailOutbox.available_at<=due),and_(EmailOutbox.status=='SENDING',EmailOutbox.locked_at<lease))).order_by(EmailOutbox.id).with_for_update(skip_locked=not tidb).limit(1))
        if not row:return None
        if row.attempts>=row.retry_limit:
            row.status='FAILED';row.last_error='Retry limit reached; administrative review required';row.claim_id=None
            return SimpleNamespace(exhausted=True)
        row.status='SENDING';row.locked_at=now;row.claim_id=secrets.token_hex(16);row.attempts+=1
        return SimpleNamespace(id=row.id,event_key=row.event_key,recipient=row.recipient,template=row.template,delivery_mode=row.delivery_mode,encrypted_payload=row.encrypted_payload,claim_id=row.claim_id,attempts=row.attempts,retry_limit=row.retry_limit,exhausted=False)

def process_one(factory=SessionLocal):
    job=claim(factory)
    if job is None:return False
    if job.exhausted:return True
    now=utcnow();values={'claim_id':None,'locked_at':None}
    try:
        cfg=mail_service.config()
        cfg.mode=job.delivery_mode or cfg.mode
        if cfg.mode in ('smtp','brevo'):
            from .security import rate_limit
            from fastapi import HTTPException
            with factory() as db:
                try:
                    rate_limit(db,'smtp_send_global','site',int(os.getenv('EMAIL_SENDS_PER_HOUR','100')),3600)
                    # Separate UTC dates avoid a first-use 24h window straddling
                    # two provider quota days. Other account traffic still counts.
                    rate_limit(db,'email_send_daily',now.date().isoformat(),int(os.getenv('EMAIL_SENDS_PER_DAY','250')),86400)
                except HTTPException as exc:
                    if exc.status_code!=429:raise
                    raise mail_service.MailRateLimitError(int(exc.headers['Retry-After'])) from None
        if mail_service.recipient_policy()=='public':
            with factory() as db:mode=mail_service.deliver(job,cfg,db=db)
        else:mode=mail_service.deliver(job,cfg)
        values.update(status='SENT',sent_at=now,delivery_mode=mode,last_error=None)
    except Exception as exc:
        throttled=isinstance(exc,mail_service.MailRateLimitError)
        permanent=isinstance(exc,(mail_service.MailConfigurationError,smtplib.SMTPAuthenticationError)) or (isinstance(exc,mail_service.MailHTTPError) and exc.permanent)
        code=getattr(exc,'smtp_code',0)
        if code and code>=500:permanent=True
        retry=throttled or (not permanent and job.attempts<job.retry_limit)
        error='Email configuration requires attention' if isinstance(exc,mail_service.MailConfigurationError) else 'SMTP authentication failed' if isinstance(exc,smtplib.SMTPAuthenticationError) else 'Email transport failed; retry scheduled' if retry else 'Email delivery failed; administrative review required'
        if isinstance(exc,mail_service.MailHTTPError):
            error=exc.safe_summary()+('; retry scheduled' if retry else '; administrative review required')
        delay=exc.retry_after+1 if throttled else (getattr(exc,'retry_after',None) or min(3600,30*2**(job.attempts-1)))
        values.update(status='QUEUED' if retry else 'FAILED',last_error=error,available_at=now+timedelta(seconds=delay))
        if throttled:values['attempts']=job.attempts-1
    with factory.begin() as db:
        db.execute(update(EmailOutbox).where(EmailOutbox.id==job.id,EmailOutbox.status=='SENDING',EmailOutbox.claim_id==job.claim_id).values(**values))
    return True

def main():
    parser=argparse.ArgumentParser(description='Nexora durable email worker; no credentials or account links are printed.')
    parser.add_argument('--once',action='store_true');parser.add_argument('--limit',type=int,default=100);parser.add_argument('--poll',type=float,default=5);parser.add_argument('--check-smtp',action='store_true')
    args=parser.parse_args()
    if args.check_smtp:
        try:
            with mail_service.smtp_connection(mail_service.config()) as smtp:smtp.noop()
            print('Gmail SMTP STARTTLS/authentication check passed. No message sent.')
        except Exception:
            print('Gmail SMTP check failed or is not configured. Details suppressed; check the private configuration.')
            raise SystemExit(1)
        return
    try:
        while True:
            processed=0
            while processed<args.limit and process_one():processed+=1
            if args.once:
                print(f'Processed {processed} email job(s). Inspect authorized outbox status; SENT in capture mode means captured locally.')
                return
            time.sleep(max(1,args.poll))
    except KeyboardInterrupt:print('Email worker stopped.')
if __name__=='__main__':main()
