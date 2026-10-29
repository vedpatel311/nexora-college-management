"""Encrypted durable email jobs. SMTP credentials and account links never enter logs."""
import json
import os
import ssl
import smtplib
import hashlib
import re
import httpx
from dataclasses import dataclass
from email.message import EmailMessage
from email.utils import formataddr
from html import escape
from pathlib import Path
from urllib.parse import urlsplit
from cryptography.fernet import Fernet
from sqlalchemy import select
from .models import EmailOutbox,AdminNotification,utcnow

ROOT=Path(__file__).resolve().parent.parent
class MailConfigurationError(Exception):pass
class MailRateLimitError(Exception):
    def __init__(self,retry_after):self.retry_after=retry_after
class MailHTTPError(Exception):
    def __init__(self,permanent=False,retry_after=None,status=None,code='unrecognized'):
        self.permanent=permanent;self.retry_after=retry_after
        self.status=status if isinstance(status,int) and 100<=status<=599 else None
        allowed={'unauthorized','permission_denied','invalid_parameter','missing_parameter','out_of_range','duplicate_parameter','method_not_allowed','not_enough_credits','account_under_validation','unrecognized'}
        self.code=code if isinstance(code,str) and code in allowed else 'unrecognized'

    def safe_summary(self):
        status=self.status
        category='authentication' if status==401 else 'permission_or_account_restriction' if status==403 else 'rate_limit' if status==429 else 'provider_unavailable' if status and status>=500 else 'invalid_provider_response' if status==201 else 'request_rejected'
        return f'Brevo HTTP {status or "unknown"}; category={category}; code={self.code}'

@dataclass
class MailConfig:
    mode:str
    enabled:bool
    host:str
    port:int
    username:str
    password:str
    starttls:bool
    sender:str
    sender_name:str
    admin:str
    capture_dir:Path

def config():
    try:port=int(os.getenv('SMTP_PORT','587'))
    except ValueError:port=0
    return MailConfig(mode=os.getenv('EMAIL_MODE','capture').lower(),enabled=os.getenv('EMAIL_ENABLED','false').lower()=='true',host=os.getenv('SMTP_HOST','smtp.gmail.com'),port=port,username=os.getenv('SMTP_USERNAME',''),password=os.getenv('SMTP_PASSWORD',''),starttls=os.getenv('SMTP_USE_STARTTLS','true').lower()=='true',sender=os.getenv('MAIL_FROM_EMAIL') or 'admissions@nexora.example',sender_name=os.getenv('MAIL_FROM_NAME','Nexora College Admissions'),admin=os.getenv('ADMISSIONS_ADMIN_EMAIL') or 'admissions@nexora.example',capture_dir=Path(os.getenv('EMAIL_CAPTURE_DIR',str(ROOT/'.local/mail-capture'))))

def base_url():
    from .settings import public_url
    value=public_url()
    url=urlsplit(value)
    if url.scheme not in ('http','https') or not url.hostname or url.username or url.password or url.query or url.fragment:
        raise MailConfigurationError('Invalid PUBLIC_BASE_URL')
    if url.scheme!='https' and url.hostname not in ('localhost','127.0.0.1','::1'):
        raise MailConfigurationError('HTTPS required for public account links')
    return value

def cipher():
    key=os.getenv('MAIL_ENCRYPTION_KEY')
    if not key:
        from .settings import production
        if production():raise MailConfigurationError('Shared MAIL_ENCRYPTION_KEY required')
        path=Path(os.getenv('MAIL_KEY_FILE',str(ROOT/'.local/mail.key')))
        path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        if not path.exists():
            import tempfile
            temporary=None
            try:
                with tempfile.NamedTemporaryFile(dir=path.parent,prefix='.mail-key-',delete=False) as out:
                    temporary=Path(out.name);out.write(Fernet.generate_key());out.flush();os.fsync(out.fileno())
                try:os.link(temporary,path)
                except FileExistsError:pass
            finally:
                if temporary:temporary.unlink(missing_ok=True)
        key=path.read_bytes()
    return Fernet(key.encode() if isinstance(key,str) else key)

SUBJECTS={
    'application_received':'Nexora College — Admission Application Received',
    'admin_application':'Nexora College — New Admission Application',
    'admission_approved':'Nexora College — Admission Approved and Student Portal Activation',
    'admission_rejected':'Nexora College — Admission Application Update',
    'activation_resend':'Nexora College — Student Portal Activation',
    'password_reset':'Nexora College — Password Reset',
    'inquiry_received':'Nexora College — Inquiry Received',
    'admin_inquiry':'Nexora College — New Contact Inquiry'}

def render(template,data):
    subject=SUBJECTS[template]
    name=data.get('name','Applicant');ref=data.get('reference','');programme=data.get('programme','')
    lines=[f'Dear {name},']
    if template=='application_received':lines += [f'We have received your application for {programme}.',f'Application reference: {ref}','Status: Pending Review','Submitting an application does not guarantee admission.']
    elif template=='admin_application':lines=['A new admission application is ready for review.',f"Applicant: {name}",f'Programme: {programme}',f'Reference: {ref}',f"Submitted: {data['submitted']}"]
    elif template in ('admission_approved','activation_resend'):
        lines += ['Your admission has been approved.' if template=='admission_approved' else 'Set up your Student Portal password using the secure link below.',f'Programme: {programme}',f'Application reference: {ref}',f"Student ID / Username: {data['student_id']}",f"Registered email: {data['email']}",f"Student Portal: {base_url()}/login",f"This single-use activation link expires in {data['expiry_hours']} hours. You create your own password; no password is included in this email."]
    elif template=='admission_rejected':
        lines += [f'Thank you for your interest in {programme}.',f'Application reference: {ref}','After review, we are unable to offer admission for this application.']
        if data.get('applicant_message'):lines.append(data['applicant_message'])
    elif template=='password_reset':lines += ['A request was made to reset your Nexora password.',f"The single-use reset link expires in {data['expiry_minutes']} minutes.",'If you did not request this, you can ignore this email.']
    elif template=='inquiry_received':lines += ['Your inquiry has been received.',f'Inquiry reference: {ref}',f"Subject: {data.get('subject') or 'General inquiry'}",'The team will review your message.']
    elif template=='admin_inquiry':lines=['A new contact inquiry is ready for review.',f'From: {name}',f'Reference: {ref}',f"Subject: {data.get('subject') or 'General inquiry'}",f"Received: {data['submitted']}"]
    link=data.get('link')
    if link:lines += ['',link]
    lines += ['',f'For assistance, use {base_url()}/contact.','Nexora College Admissions']
    text='\n'.join(lines)
    html='''<!doctype html><html><head><meta name="viewport" content="width=device-width,initial-scale=1"></head><body style="margin:0;background:#f3f6fa;font:15px/1.6 Arial,sans-serif;color:#17324f"><div style="max-width:600px;margin:24px auto;background:white;border:1px solid #dbe4ed"><div style="padding:20px 26px;background:#082b53;color:white;font-size:24px;font-weight:bold">NEXORA</div><div style="padding:26px"><h1 style="font-size:21px">'''+escape(subject.replace('Nexora College — ',''))+'''</h1>'''+''.join('<p>'+escape(line)+'</p>' for line in lines if line and line!=link)
    if link:html+='<p><a style="display:inline-block;padding:12px 18px;background:#0065ba;color:white;text-decoration:none;border-radius:3px" href="'+escape(link,quote=True)+'">'+('Review in Admin Portal' if template.startswith('admin_') else 'Reset Password' if template=='password_reset' else 'Set Up Your Password')+'</a></p>'
    html+='</div></div></body></html>'
    return {'subject':subject,'text':text,'html':html}

def recipient_policy():
    value=os.getenv('EMAIL_RECIPIENT_POLICY','allowlist').lower()
    if value not in ('allowlist','public'):
        raise MailConfigurationError('Invalid recipient policy')
    return value


def authorize_recipient(db,event_key,recipient,template):
    """Public delivery is bound to persisted records, never a caller-selected target."""
    from .models import Admission,Enquiry,Student,User,AccountToken
    from email_validator import validate_email
    try:normalized=validate_email(recipient,check_deliverability=False).normalized.lower()
    except Exception:raise MailConfigurationError('Invalid saved recipient') from None
    match=re.fullmatch(r'(admission|inquiry|user):([0-9]+):(.+)',event_key)
    if not match:raise MailConfigurationError('Unsupported email event')
    kind,record_id,event=match.groups();record_id=int(record_id)
    expected=None
    if kind=='admission':
        record=db.get(Admission,record_id)
        if record:
            if (template,event) in (('application_received','ack'),('admission_rejected','rejected')):
                expected=record.email
            elif template=='admin_application' and event=='admin':expected=config().admin
            elif (template=='admission_approved' and event=='approved') or (template=='activation_resend' and re.fullmatch(r'activation:[a-f0-9]+',event)):
                student=db.get(Student,record.student_id) if record.student_id else None
                user=db.get(User,student.user_id) if student else None
                if user and user.email.lower()==record.email.lower():expected=user.email
    elif kind=='inquiry':
        record=db.get(Enquiry,record_id)
        if record:
            if template=='inquiry_received' and event=='ack':expected=record.email
            elif template=='admin_inquiry' and event=='admin':expected=config().admin
    elif kind=='user' and template=='password_reset' and re.fullmatch(r'reset:[0-9]+',event):
        user=db.get(User,record_id);token=db.get(AccountToken,int(event.split(':')[1]))
        if user and user.active and user.account_status=='ACTIVE' and token and token.user_id==user.id and token.purpose=='reset':expected=user.email
    if not expected or normalized!=expected.lower():
        raise MailConfigurationError('Email recipient does not match its saved event')


def queue(db,event_key,recipient,template,data):
    if recipient_policy()=='public':authorize_recipient(db,event_key,recipient,template)
    existing=db.scalar(select(EmailOutbox).where(EmailOutbox.event_key==event_key))
    if existing:return existing
    payload=render(template,data)
    row=EmailOutbox(event_key=event_key,recipient=recipient,template=template,encrypted_payload=cipher().encrypt(json.dumps(payload).encode()).decode(),retry_limit=int(os.getenv('EMAIL_MAX_ATTEMPTS','5')),delivery_mode=config().mode)
    db.add(row)
    return row

def notify(db,event_key,kind,record_id,title):
    row=AdminNotification(event_key=event_key,kind=kind,record_id=record_id,title=title)
    db.add(row)

def payload(row):return json.loads(cipher().decrypt(row.encrypted_payload.encode()))

def build_message(row,cfg):
    data=payload(row)
    msg=EmailMessage();msg['From']=formataddr((cfg.sender_name,cfg.sender));msg['To']=row.recipient;msg['Subject']=data['subject']
    msg['Message-ID']=f'<nexora-outbox-{row.id}@nexora.local>'
    msg.set_content(data['text']);msg.add_alternative(data['html'],subtype='html')
    return msg

def validate_smtp(cfg):
    if cfg.mode!='smtp' or not cfg.enabled:raise MailConfigurationError('SMTP sending is not enabled')
    if not cfg.username or not cfg.password or not os.getenv('MAIL_FROM_EMAIL') or not os.getenv('ADMISSIONS_ADMIN_EMAIL'):
        raise MailConfigurationError('Required SMTP configuration is missing')
    if cfg.host!='smtp.gmail.com' or cfg.port!=587 or not cfg.starttls:
        raise MailConfigurationError('Gmail SMTP requires smtp.gmail.com:587 with STARTTLS')

def brevo_key_status():
    key=os.getenv('BREVO_API_KEY','')
    if not key:return 'missing'
    if key[0:1] in ('"',"'") or key[-1:] in ('"',"'"):return 'surrounding_quotes'
    if any(c.isspace() for c in key):return 'whitespace'
    if not key.isascii():return 'non_ascii'
    if key.startswith('xsmtpsib-'):return 'smtp_key'
    return 'plausible_api_key' if key.startswith('xkeysib-') else 'unrecognized_format'


def check_brevo_provider():
    """Read-only provider probes. Never return raw account/sender/error data."""
    result={'key_status':brevo_key_status(),'recipient_policy':recipient_policy(),
            'account_http':None,'senders_http':None,'authenticated':False,
            'sender_active':None,'transactional_enabled':None,'errors':[]}
    if result['key_status'] not in ('plausible_api_key','unrecognized_format'):return result
    cfg=config()
    if cfg.mode!='brevo':
        result['errors'].append('Brevo mode is not selected');return result
    with httpx.Client(timeout=httpx.Timeout(3.0,connect=2.0),follow_redirects=False,trust_env=False) as client:
        for resource in ('account','senders'):
            try:
                response=client.get('https://api.brevo.com/v3/'+resource,
                    headers={'api-key':os.environ['BREVO_API_KEY'],'accept':'application/json'})
                result[resource+'_http']=response.status_code
                if response.status_code!=200:
                    try:data=response.json();code=data.get('code') if isinstance(data,dict) else None
                    except Exception:code=None
                    result['errors'].append(MailHTTPError(status=response.status_code,code=code).safe_summary())
                    continue
                result['authenticated']=True
                data=response.json()
                if resource=='account':
                    enabled=data.get('relay',{}).get('enabled')
                    result['transactional_enabled']=enabled if isinstance(enabled,bool) else None
                else:
                    result['sender_active']=any(isinstance(row,dict) and str(row.get('email','')).lower()==cfg.sender.lower() and row.get('active') is True for row in data.get('senders',[]))
            except Exception:
                result['errors'].append('Provider '+resource+' check unavailable')
    return result


def validate_brevo(cfg,require_enabled=True):
    if cfg.mode!='brevo' or (require_enabled and not cfg.enabled):raise MailConfigurationError('HTTPS email sending is not enabled')
    if brevo_key_status()=='missing' or (require_enabled and brevo_key_status() not in ('plausible_api_key','unrecognized_format')):
        raise MailConfigurationError('Brevo API key has invalid private configuration')
    from email_validator import validate_email
    try:
        for name in ('MAIL_FROM_EMAIL','ADMISSIONS_ADMIN_EMAIL'):
            validate_email(os.environ[name],check_deliverability=False)
    except Exception:raise MailConfigurationError('Verified sender/admin addresses required') from None

def deliver_brevo(row,cfg):
    validate_brevo(cfg)
    data=payload(row)
    # Stable across retries/restarts; no applicant data or token in this key.
    identity=hashlib.sha256(base_url().encode()).hexdigest()[:16]+f'-outbox-{row.id}'
    body={'sender':{'name':cfg.sender_name,'email':cfg.sender},'to':[{'email':row.recipient}],
          'subject':data['subject'],'htmlContent':data['html'],'textContent':data['text'],
          'headers':{'IdempotencyKey':identity}}
    # Fixed endpoint, HTTPS verification on, no redirects, no transport debug.
    with httpx.Client(timeout=httpx.Timeout(2.0,connect=1.0,pool=1.0),follow_redirects=False,trust_env=False) as client:
        response=client.post('https://api.brevo.com/v3/smtp/email',headers={'api-key':os.environ['BREVO_API_KEY'],'accept':'application/json'},json=body)
    if response.status_code==201:
        try:
            if not response.json().get('messageId'):raise ValueError()
        except Exception:raise MailHTTPError(status=201) from None
        return 'brevo'
    # Provider confirms the same idempotency key was accepted previously.
    if response.status_code==400:
        try:
            detail=response.json()
            if detail.get('code')=='duplicate_parameter' and 'idempotenc' in detail.get('message','').lower():return 'brevo'
        except Exception:pass
    retry_after=None
    if response.status_code==429:
        try:retry_after=min(86400,max(30,int(response.headers.get('retry-after','60'))))
        except ValueError:retry_after=60
    try:
        detail=response.json()
        code=detail.get('code') if isinstance(detail,dict) else None
    except Exception:code=None
    raise MailHTTPError(permanent=400<=response.status_code<500 and response.status_code not in (408,409,429),retry_after=retry_after,status=response.status_code,code=code)

def smtp_connection(cfg):
    validate_smtp(cfg)
    smtp=smtplib.SMTP(cfg.host,cfg.port,timeout=30)
    try:
        smtp.ehlo();smtp.starttls(context=ssl.create_default_context());smtp.ehlo();smtp.login(cfg.username,cfg.password)
        return smtp
    except Exception:
        smtp.close();raise

def deliver(row,cfg,db=None):
    policy=recipient_policy()
    if policy=='public':
        if db is None:raise MailConfigurationError('Recipient authorization database required')
        authorize_recipient(db,row.event_key,row.recipient,row.template)
    allowlist={v.strip().lower() for v in os.getenv('EMAIL_RECIPIENT_ALLOWLIST','').split(',') if v.strip()}
    if policy=='allowlist' and cfg.mode in ('smtp','brevo') and allowlist and row.recipient.lower() not in allowlist:
        raise MailConfigurationError('Recipient is outside the hosted test allowlist')
    if cfg.mode=='brevo':return deliver_brevo(row,cfg)
    message=build_message(row,cfg)
    if cfg.mode=='capture':
        cfg.capture_dir.mkdir(mode=0o700,parents=True,exist_ok=True)
        path=cfg.capture_dir/f'outbox-{row.id}.eml'
        # Stable file per event; restarts do not create duplicate capture files.
        temporary=path.with_suffix('.tmp')
        with open(temporary,'wb',opener=lambda p,f:os.open(p,f,0o600)) as stream:stream.write(message.as_bytes())
        os.replace(temporary,path)
        return 'capture'
    if cfg.mode!='smtp':raise MailConfigurationError('Unsupported email mode')
    with smtp_connection(cfg) as smtp:smtp.send_message(message)
    return 'smtp'
