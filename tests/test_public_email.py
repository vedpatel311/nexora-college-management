"""Public recipient binding; all provider calls use synthetic HTTP responses."""
import json
from datetime import timedelta
import httpx
import pytest
from sqlalchemy import select,func
from test_workflows import client,login
from test_phase2a import submit,approve,raw_token,setup,BODY
from test_render_free import mock_http,render_env
from app import mail_service,email_worker
from app.models import EmailOutbox,Admission,User,Enrollment,utcnow
from app.settings import validate_production


def public(monkeypatch):
    for k,v in {'EMAIL_RECIPIENT_POLICY':'public','EMAIL_MODE':'brevo','EMAIL_ENABLED':'true','EMAIL_PROCESSING':'manual','BREVO_API_KEY':'SYNTHETIC_KEY','MAIL_FROM_EMAIL':'owner@example.com','ADMISSIONS_ADMIN_EMAIL':'owner@example.com','EMAIL_RECIPIENT_ALLOWLIST':'owner@example.com'}.items():monkeypatch.setenv(k,v)


def drain(client):
    while email_worker.process_one(client.factory):pass


@pytest.mark.parametrize('decision',['approved','rejected'])
def test_unknown_public_applicant_ack_admin_and_decision(client,monkeypatch,decision):
    public(monkeypatch);calls=[]
    def handler(request):
        calls.append(json.loads(request.content));return httpx.Response(201,json={'messageId':'synthetic'})
    mock_http(monkeypatch,handler)
    submit(client);submit(client)
    headers=login(client,'admin')
    for _ in range(2):assert client.post('/api/admin/admissions/1/review',headers=headers,json={'decision':decision}).status_code==200
    drain(client)
    assert len(calls)==3
    assert [c['to'][0]['email'] for c in calls]==[BODY['email'],'owner@example.com',BODY['email']]
    with client.factory() as db:
        assert db.scalar(select(func.count()).select_from(Admission))==1
        assert db.scalar(select(func.count()).select_from(Enrollment))==(1 if decision=='approved' else 0)
        assert all(r.status=='SENT' for r in db.scalars(select(EmailOutbox)))
    if decision=='approved':
        assert setup(client,raw_token(client,'admission_approved')).status_code==200
        assert setup(client,raw_token(client,'admission_approved')).status_code==400


@pytest.mark.parametrize('template',['application_received','admin_application','admission_approved','password_reset'])
def test_saved_job_recipient_substitution_is_blocked(client,monkeypatch,template):
    public(monkeypatch);submit(client);approve(client)
    if template=='password_reset':
        setup(client,raw_token(client,'admission_approved'))
        client.post('/api/auth/forgot-password',json={'email':BODY['email']})
    with client.factory() as db:
        row=db.scalar(select(EmailOutbox).where(EmailOutbox.template==template))
        row.recipient='attacker@example.com';target=row.id;db.commit()
    calls=[]
    mock_http(monkeypatch,lambda request:(calls.append(json.loads(request.content)) or httpx.Response(201,json={'messageId':'synthetic'})))
    drain(client)
    with client.factory() as db:assert db.get(EmailOutbox,target).status=='FAILED'
    assert all(c['to'][0]['email']!='attacker@example.com' for c in calls)


def test_public_reset_only_registered_address_and_single_request(client,monkeypatch):
    public(monkeypatch);submit(client);approve(client);setup(client,raw_token(client,'admission_approved'))
    for address in (BODY['email'],BODY['email'],'unknown@example.com'):
        assert client.post('/api/auth/forgot-password',json={'email':address}).status_code==200
    with client.factory() as db:
        rows=list(db.scalars(select(EmailOutbox).where(EmailOutbox.template=='password_reset')))
        assert len(rows)==1 and rows[0].recipient==BODY['email']
    calls=[];mock_http(monkeypatch,lambda request:(calls.append(json.loads(request.content)) or httpx.Response(201,json={'messageId':'synthetic'})))
    drain(client)
    assert len(calls)==4


def test_public_failed_email_admin_retry_without_new_account(client,monkeypatch):
    public(monkeypatch);submit(client);approve(client)
    calls=[];state={'status':401}
    def handler(request):
        if state['status']==201:calls.append(json.loads(request.content))
        return httpx.Response(state['status'],json={'messageId':'synthetic'})
    mock_http(monkeypatch,handler);drain(client)
    headers=login(client,'student')
    assert client.post('/api/admin/email-outbox/3/retry',headers=headers).status_code==403
    headers=login(client,'admin')
    assert client.post('/api/admin/email-outbox/3/retry',json={'recipient':'attacker@example.com'},headers=headers).status_code==200
    assert client.post('/api/admin/email-outbox/3/retry',headers=headers).status_code==409
    state['status']=201
    drain(client)
    assert len(calls)==1 and calls[0]['to'][0]['email']==BODY['email']
    with client.factory() as db:
        assert db.get(EmailOutbox,3).status=='SENT'
        assert db.scalar(select(func.count()).select_from(Enrollment))==1


def test_public_unknown_events_rejected_before_queue(client,monkeypatch):
    public(monkeypatch)
    with client.factory() as db,pytest.raises(mail_service.MailConfigurationError):
        mail_service.queue(db,'arbitrary','anyone@example.com','application_received',{})


def test_public_production_without_allowlist(monkeypatch,tmp_path):
    render_env(monkeypatch,tmp_path);monkeypatch.setenv('EMAIL_RECIPIENT_POLICY','public');monkeypatch.delenv('EMAIL_RECIPIENT_ALLOWLIST')
    validate_production()
    monkeypatch.setenv('EMAIL_RECIPIENT_POLICY','anything')
    with pytest.raises(RuntimeError):validate_production()


def test_public_activation_resend_bound_to_enrolled_account(client,monkeypatch):
    from app.models import AccountToken
    public(monkeypatch);submit(client);headers,_,_=approve(client)
    with client.factory() as db:
        for token in db.scalars(select(AccountToken)):token.created_at=utcnow()-timedelta(minutes=6)
        db.commit()
    assert client.post('/api/admin/admissions/1/resend-activation',headers=headers).status_code==200
    calls=[];mock_http(monkeypatch,lambda request:(calls.append(json.loads(request.content)) or httpx.Response(201,json={'messageId':'synthetic'})))
    drain(client)
    with client.factory() as db:
        row=db.scalar(select(EmailOutbox).where(EmailOutbox.template=='activation_resend'))
        assert row.status=='SENT' and row.recipient==BODY['email']
        assert db.scalar(select(func.count()).select_from(Enrollment))==1
    assert setup(client,raw_token(client,'activation_resend')).status_code==200


@pytest.mark.parametrize('code',[429,503])
def test_public_provider_temporary_failure_retains_job_for_retry(client,monkeypatch,code):
    public(monkeypatch);submit(client)
    mock_http(monkeypatch,lambda request:httpx.Response(code,headers={'Retry-After':'120'}))
    email_worker.process_one(client.factory)
    with client.factory() as db:
        row=db.get(EmailOutbox,1)
        assert row.status=='QUEUED' and row.attempts==1
        assert row.available_at>utcnow()
        assert db.scalar(select(func.count()).select_from(Admission))==1


def test_public_inquiry_ack_and_admin_notice(client,monkeypatch):
    public(monkeypatch)
    assert client.post('/api/enquiries',json={'name':'Synthetic Public Tester','email':'new-inquiry@example.com','message':'Synthetic public inquiry recipient test.'}).status_code==201
    calls=[];mock_http(monkeypatch,lambda request:(calls.append(json.loads(request.content)) or httpx.Response(201,json={'messageId':'synthetic'})))
    drain(client)
    assert [v['to'][0]['email'] for v in calls]==['new-inquiry@example.com','owner@example.com']
