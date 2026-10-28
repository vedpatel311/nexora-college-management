"""Full account lifecycle/outbox tests use isolated databases and fake identities only."""
from datetime import timedelta
from pathlib import Path
from urllib.parse import urlsplit,parse_qs
from unittest.mock import Mock
import smtplib
import pytest
from sqlalchemy import select,func
from test_workflows import client,login
from app.models import (User,Student,Admission,AdmissionHistory,Enrollment,AccountToken,EmailOutbox,AdminNotification,InquiryHistory,Enquiry,FeeRecord,utcnow)
from app import mail_service,email_worker
from app.security import hash_token

BODY={'name':'Synthetic Applicant','email':'new@example.com','phone':'9876543210','programme_id':1}

def submit(client,body=None,key='test-request'):
    response=client.post('/api/admissions',headers={'Idempotency-Key':key},json=body or BODY)
    assert response.status_code==201
    return response.json()

def approve(client,email=BODY['email']):
    headers=login(client,'admin')
    row=next(r for r in client.get('/api/admin/admissions').json() if r['email']==email)
    response=client.post(f"/api/admin/admissions/{row['id']}/review",headers=headers,json={'decision':'approved','note':'Synthetic verified documents'})
    assert response.status_code==200
    return headers,row['id'],response.json()['student_id']

def raw_token(client,template):
    with client.factory() as db:
        row=db.scalar(select(EmailOutbox).where(EmailOutbox.template==template).order_by(EmailOutbox.id.desc()))
        text=mail_service.payload(row)['text']
    link=next(line for line in text.splitlines() if '#token=' in line)
    return parse_qs(urlsplit(link).fragment)['token'][0]

def setup(client,raw,purpose='activate',password='Synthetic-password-123'):
    return client.post('/api/auth/'+purpose,json={'token':raw,'password':password,'confirm_password':password})

@pytest.mark.parametrize('slug',['bca','mca','bsc-it','msc-it'])
def test_four_programmes_atomic_approval_and_login(client,slug):
    headers=login(client,'admin')
    course=next(c for c in client.get('/api/courses').json() if c['slug']==slug)
    assert client.post(f"/api/admin/courses/{course['id']}",headers=headers,json={'description':course['description'],'programme_id':1}).status_code==200
    receipt=submit(client,{**BODY,'course_id':course['id']})
    assert receipt['reference'].startswith('NEX-APP-2026-')
    with client.factory() as db:
        assert db.scalar(select(func.count()).select_from(User))==3
        assert db.scalar(select(func.count()).select_from(EmailOutbox))==2
        assert db.scalar(select(func.count()).select_from(AdminNotification))==1
        assert db.scalar(select(func.count()).select_from(AdmissionHistory))==1
        assert db.scalar(select(Admission.phone))=='+919876543210'
    headers,app_id,number=approve(client)
    with client.factory() as db:
        account=db.scalar(select(User).where(User.email==BODY['email']))
        assert account.account_status=='PENDING_ACTIVATION' and not account.active
        assert account.password_hash.startswith('$argon2id$')
        assert db.scalar(select(func.count()).select_from(Enrollment))==1
        assert db.scalar(select(func.count()).select_from(FeeRecord))==0
        enrollment=db.scalar(select(Enrollment));assert enrollment.admission_id==app_id and enrollment.programme_id==1
    raw=raw_token(client,'admission_approved')
    with client.factory() as db:
        assert db.scalar(select(AccountToken.token_hash))==hash_token(raw)
        assert raw not in db.scalar(select(EmailOutbox.encrypted_payload).where(EmailOutbox.template=='admission_approved'))
    assert setup(client,raw).status_code==200
    assert setup(client,raw).status_code==400
    for identity in [{'username':number},{'email':BODY['email']}]:
        response=client.post('/api/auth/login',json={**identity,'password':'Synthetic-password-123'})
        assert response.status_code==200
        assert client.get('/api/dashboard/student').json()['enrollment_no']==number
        assert client.get('/api/dashboard/admin').status_code==403
        assert client.get('/api/dashboard/faculty').status_code==403
        assert client.post('/api/auth/logout',headers={'X-CSRF-Token':response.json()['csrf_token']}).status_code==200
    assert client.post('/api/auth/login',json={'username':number,'password':'wrong'}).status_code==401


def test_idempotency_retry_and_genuine_repeat_policy(client):
    first=submit(client)
    assert submit(client)['reference']==first['reference']
    assert submit(client,key='network-reload')['reference']==first['reference']
    assert client.post('/api/admissions',headers={'Idempotency-Key':'test-request'},json={**BODY,'name':'Changed person'}).status_code==409
    assert client.post('/api/admissions',json={**BODY,'name':'New application same cycle'}).status_code==409
    with client.factory() as db:
        assert db.scalar(select(func.count()).select_from(Admission))==1
        assert db.scalar(select(func.count()).select_from(EmailOutbox))==2
    headers=login(client,'admin')
    assert client.post('/api/admin/admissions/1/review',headers=headers,json={'decision':'rejected'}).status_code==200
    assert client.post('/api/admin/admission-cycles',headers=headers,json={'code':'2027','name':'2027 Admissions'}).status_code==201
    again=submit(client,key='new-cycle')
    assert again['reference']!=first['reference']
    with client.factory() as db:assert db.scalar(select(func.count()).select_from(Admission))==2


def test_approval_rejection_history_and_conflict_rollback(client):
    submit(client)
    headers,app_id,number=approve(client)
    assert client.post(f'/api/admin/admissions/{app_id}/review',headers=headers,json={'decision':'approved'}).json()['already_processed']
    assert client.post(f'/api/admin/admissions/{app_id}/review',headers=headers,json={'decision':'rejected'}).status_code==409
    with client.factory() as db:
        assert db.scalar(select(func.count()).select_from(Enrollment))==1
        assert db.scalar(select(func.count()).select_from(AdmissionHistory))==2
        assert db.scalar(select(func.count()).select_from(EmailOutbox))==3
        history=db.scalar(select(AdmissionHistory))
        history.reason='Illegal mutation'
        with pytest.raises(RuntimeError):db.commit()
        db.rollback()
    submit(client,{**BODY,'email':'rejected@example.com'},key='reject')
    assert client.post('/api/admin/admissions/2/review',headers=headers,json={'decision':'rejected','note':'INTERNAL PRIVATE NOTE','applicant_message':'We are unable to offer a place.'}).status_code==200
    assert client.post('/api/admin/admissions/2/review',headers=headers,json={'decision':'rejected'}).json()['already_processed']
    with client.factory() as db:
        assert db.scalar(select(User.id).where(User.email=='rejected@example.com')) is None
        row=db.scalar(select(EmailOutbox).where(EmailOutbox.template=='admission_rejected'))
        text=mail_service.payload(row)['text']
        assert 'INTERNAL PRIVATE NOTE' not in text and 'We are unable to offer a place.' in text
    # Conflict with an existing real account cannot overwrite its password/profile.
    with client.factory() as db:
        db.add(User(name='Existing account',email='conflict@example.com',role='faculty',password_hash='unchanged',active=True));db.commit()
    submit(client,{**BODY,'email':'conflict@example.com'},key='conflict')
    assert client.post('/api/admin/admissions/3/review',headers=headers,json={'decision':'approved'}).status_code==409
    with client.factory() as db:
        assert db.get(Admission,3).status=='pending'
        assert db.scalar(select(User.password_hash).where(User.email=='conflict@example.com'))=='unchanged'
        assert db.scalar(select(func.count()).select_from(Enrollment))==1


def test_expired_activation_resend_and_password_reset(client):
    submit(client);headers,app_id,number=approve(client)
    old=raw_token(client,'admission_approved')
    assert client.post(f'/api/admin/admissions/{app_id}/resend-activation',headers=headers).status_code==429
    with client.factory() as db:
        token=db.scalar(select(AccountToken));token.expires_at=utcnow()-timedelta(seconds=1);token.created_at=utcnow()-timedelta(minutes=6);db.commit()
    assert setup(client,old).status_code==400
    assert client.post(f'/api/admin/admissions/{app_id}/resend-activation',headers=headers).status_code==200
    raw=raw_token(client,'activation_resend')
    assert setup(client,old).status_code==400
    assert setup(client,raw,password='weak').status_code==422
    assert setup(client,raw).status_code==200
    auth=client.post('/api/auth/login',json={'username':number,'password':'Synthetic-password-123'}).json()
    expected=client.post('/api/auth/forgot-password',json={'email':BODY['email']})
    unknown=client.post('/api/auth/forgot-password',json={'email':'unknown@example.com'})
    assert expected.status_code==unknown.status_code==200 and expected.json()==unknown.json()
    reset=raw_token(client,'password_reset')
    assert setup(client,reset,purpose='reset-password',password='Changed-password-456').status_code==200
    assert setup(client,reset,purpose='reset-password').status_code==400
    assert client.get('/api/auth/me').status_code==401
    assert client.post('/api/auth/login',json={'username':number,'password':'Synthetic-password-123'}).status_code==401
    assert client.post('/api/auth/login',json={'email':BODY['email'],'password':'Changed-password-456'}).status_code==200


def test_filters_pagination_cycle_controls_and_unauthorized_access(client):
    submit(client)
    submit(client,{**BODY,'name':'Second Applicant','email':'second@example.com'},key='second')
    headers=login(client,'admin')
    result=client.get('/api/admin/admissions/search?per_page=1').json()
    assert result['total']==2 and len(result['items'])==1 and result['counts']['pending']==2
    assert client.get('/api/admin/admissions/search?q=Second').json()['total']==1
    assert client.get('/api/admin/admissions/search?status=rejected').json()['total']==0
    assert client.get('/api/admin/admissions/search?page=2&per_page=1').json()['items'][0]['email']==BODY['email']
    assert client.get('/api/admin/admissions/1').json()['history'][0]['new_status']=='pending'
    assert client.get('/api/admin/notifications').json()
    for role in ('student','faculty'):
        headers=login(client,role)
        for path in ['/api/admin/admissions/search','/api/admin/admissions/1','/api/admin/email-outbox','/api/admin/notifications','/api/admin/admission-cycles']:
            assert client.get(path).status_code==403
        assert client.post('/api/admin/admissions/1/review',headers=headers,json={'decision':'approved'}).status_code==403


def test_capture_templates_worker_and_no_duplicate_jobs(client):
    from email import policy
    from email.parser import BytesParser
    submit(client);approve(client)
    while email_worker.process_one(client.factory):pass
    with client.factory() as db:
        rows=db.scalars(select(EmailOutbox)).all()
        assert len(rows)==3 and all(r.status=='SENT' and r.delivery_mode=='capture' for r in rows)
        for row in rows:
            file=mail_service.config().capture_dir/f'outbox-{row.id}.eml'
            message=BytesParser(policy=policy.default).parsebytes(file.read_bytes())
            assert message.get_body(preferencelist=('plain',)) and message.get_body(preferencelist=('html',))
            assert 'password:' not in message.get_body(preferencelist=('plain',)).get_content().lower()
        ack=next(r for r in rows if r.template=='application_received')
        assert 'does not guarantee admission' in mail_service.payload(ack)['text']
        admin=next(r for r in rows if r.template=='admin_application')
        link=next(line for line in mail_service.payload(admin)['text'].splitlines() if '/portal/admin/' in line)
        assert BODY['email'] not in link
        mail_service.queue(db,ack.event_key,ack.recipient,ack.template,{'name':'Ignored duplicate'})
        db.commit();assert db.scalar(select(func.count()).select_from(EmailOutbox))==3
    assert not email_worker.process_one(client.factory)


def test_worker_failure_backoff_recovery_and_admin_retry(client,monkeypatch):
    submit(client)
    real=mail_service.deliver
    def fail(*args):raise OSError('SYNTHETIC confidential transport information')
    monkeypatch.setattr(mail_service,'deliver',fail)
    assert email_worker.process_one(client.factory)
    with client.factory() as db:
        row=db.get(EmailOutbox,1)
        assert row.status=='QUEUED' and row.attempts==1 and row.available_at>utcnow()
        assert 'confidential' not in row.last_error
        row.status='SENDING';row.locked_at=utcnow()-timedelta(minutes=10);row.claim_id='abandoned';db.commit()
    monkeypatch.setattr(mail_service,'deliver',real)
    assert email_worker.process_one(client.factory)
    with client.factory() as db:assert db.get(EmailOutbox,1).status=='SENT'
    monkeypatch.setenv('EMAIL_MODE','smtp');monkeypatch.setenv('EMAIL_ENABLED','false')
    with client.factory() as db:db.get(EmailOutbox,2).delivery_mode='smtp';db.commit()
    assert email_worker.process_one(client.factory)
    with client.factory() as db:assert db.get(EmailOutbox,2).status=='FAILED'
    headers=login(client,'admin')
    monkeypatch.setenv('EMAIL_MODE','capture')
    assert client.post('/api/admin/email-outbox/2/retry',headers=headers).status_code==200
    assert email_worker.process_one(client.factory)
    with client.factory() as db:
        assert db.get(EmailOutbox,2).status=='SENT' and db.get(EmailOutbox,2).attempts==2
        assert db.scalar(select(func.count()).select_from(EmailOutbox))==2


def test_smtp_starttls_auth_and_transport_mock(client,monkeypatch):
    monkeypatch.setenv('EMAIL_MODE','smtp');monkeypatch.setenv('EMAIL_ENABLED','true')
    submit(client)
    for key in ('SMTP_USERNAME','MAIL_FROM_EMAIL','ADMISSIONS_ADMIN_EMAIL'):monkeypatch.setenv(key,'synthetic@example.com')
    monkeypatch.setenv('SMTP_PASSWORD','SYNTHETIC_TEST_APP_PASSWORD')
    smtp=Mock();smtp.__enter__=Mock(return_value=smtp);smtp.__exit__=Mock(return_value=False)
    factory=Mock(return_value=smtp);monkeypatch.setattr(smtplib,'SMTP',factory)
    assert email_worker.process_one(client.factory)
    factory.assert_called_once_with('smtp.gmail.com',587,timeout=30)
    smtp.starttls.assert_called_once();smtp.login.assert_called_once();smtp.send_message.assert_called_once()
    with client.factory() as db:assert db.get(EmailOutbox,1).delivery_mode=='smtp'


def test_inquiry_notifications_idempotency_status_history(client):
    body={'name':'Synthetic Sender','email':'sender@example.com','subject':'Question about admissions','message':'Please explain the application process.','phone':''}
    headers={'Idempotency-Key':'inquiry-retry'}
    first=client.post('/api/enquiries',headers=headers,json=body)
    assert first.status_code==201
    assert client.post('/api/enquiries',headers=headers,json=body).json()==first.json()
    auth=login(client,'admin')
    data=client.get('/api/admin/enquiries/search?status=open&q=Sender').json()
    assert data['total']==1
    assert client.post('/api/admin/enquiries/1/status',headers=auth,json={'status':'in_progress','note':'Internal follow-up'}).status_code==200
    assert client.post('/api/admin/enquiries/1/status',headers=auth,json={'status':'resolved','note':'Resolved internally'}).status_code==200
    record=client.get('/api/admin/enquiries/1').json()
    assert len(record['history'])==3 and len(record['emails'])==2
    with client.factory() as db:
        assert db.scalar(select(func.count()).select_from(Enrollment))==0
        assert db.scalar(select(func.count()).select_from(User))==3
        assert db.scalar(select(func.count()).select_from(EmailOutbox))==2
        assert db.scalar(select(func.count()).select_from(AdminNotification))==1


def test_rate_limits_origin_validation_and_safe_validation_errors(client,monkeypatch):
    monkeypatch.setenv('ADMISSION_RATE_LIMIT','2')
    assert client.post('/api/admissions',json=BODY).status_code==201
    assert client.post('/api/admissions',json=BODY).status_code==201
    assert client.post('/api/admissions',json=BODY).status_code==429
    assert client.post('/api/auth/login',headers={'Origin':'https://attacker.invalid'},json={'email':'student@nexora.test','password':'Test-password-123'}).status_code==403
    response=client.post('/api/auth/activate',json={'token':'SECRET_TEST_VALUE','password':'weak','confirm_password':'weak'})
    assert response.status_code==422 and 'SECRET_TEST_VALUE' not in response.text
    monkeypatch.setenv('LOGIN_RATE_LIMIT','1')
    assert client.post('/api/auth/login',json={'username':'missing','password':'bad'}).status_code==401
    assert client.post('/api/auth/login',json={'username':'missing','password':'bad'}).status_code==429


@pytest.mark.parametrize('changes',[
    {'email':'invalid'}, {'phone':'123'}, {'name':''}, {'programme_id':999999},
    {'programme_id':None}, {'course_id':999999},
])
def test_invalid_applications_do_not_create_records(client,changes):
    assert client.post('/api/admissions',json={**BODY,**changes}).status_code==422
    with client.factory() as db:
        assert db.scalar(select(func.count()).select_from(Admission))==0
        assert db.scalar(select(func.count()).select_from(EmailOutbox))==0


def test_closed_course_cannot_be_bypassed_and_closed_cycle_allows_safe_retry(client):
    from app.models import PublicCourse,AdmissionCycle
    receipt=submit(client)
    with client.factory() as db:
        course=db.scalar(select(PublicCourse).where(PublicCourse.slug=='mca'))
        course.programme_id=1;course.accepts_applications=False;db.commit()
    assert client.post('/api/admissions',json={**BODY,'email':'closed@example.com'}).status_code==422
    with client.factory() as db:
        db.scalar(select(AdmissionCycle)).active=False;db.commit()
    assert submit(client)['reference']==receipt['reference']
    assert client.get('/api/admissions/options').json()['open'] is False
    assert client.post('/api/admissions',json={**BODY,'email':'new-cycle-closed@example.com'}).status_code==409


def test_capture_backlog_does_not_send_when_configuration_changes(client,monkeypatch):
    submit(client)
    monkeypatch.setenv('EMAIL_MODE','smtp');monkeypatch.setenv('EMAIL_ENABLED','true')
    smtp=Mock();monkeypatch.setattr(smtplib,'SMTP',smtp)
    assert email_worker.process_one(client.factory)
    smtp.assert_not_called()
    with client.factory() as db:assert db.get(EmailOutbox,1).delivery_mode=='capture'


def test_outbox_failure_rolls_back_application_and_history(client,monkeypatch):
    def broken(*args,**kwargs):raise mail_service.MailConfigurationError('Synthetic missing encryption key')
    monkeypatch.setattr(mail_service,'cipher',broken)
    response=client.post('/api/admissions',json=BODY)
    assert response.status_code==500
    assert 'Synthetic missing encryption key' not in response.text
    with client.factory() as db:
        for model in (Admission,AdmissionHistory,AdminNotification,EmailOutbox):
            assert db.scalar(select(func.count()).select_from(model))==0


def test_expired_reset_and_confirmation_mismatch(client):
    submit(client);approve(client)
    activation=raw_token(client,'admission_approved')
    assert client.post('/api/auth/activate',json={'token':activation,'password':'Synthetic-password-123','confirm_password':'Other-password-456'}).status_code==422
    assert setup(client,activation).status_code==200
    assert client.post('/api/auth/forgot-password',json={'email':BODY['email']}).status_code==200
    reset=raw_token(client,'password_reset')
    with client.factory() as db:
        db.scalar(select(AccountToken).where(AccountToken.purpose=='reset')).expires_at=utcnow()-timedelta(seconds=1);db.commit()
    assert setup(client,reset,purpose='reset-password').status_code==400


def test_history_sql_is_append_only(client):
    from sqlalchemy import text
    submit(client)
    with client.factory() as db:
        with pytest.raises(RuntimeError):db.execute(text("UPDATE admission_history SET reason='forbidden'"))
        db.rollback()
        with pytest.raises(RuntimeError):db.execute(text('DELETE FROM inquiry_history'))
