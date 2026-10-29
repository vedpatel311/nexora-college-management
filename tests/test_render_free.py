"""Render production, HTTPS email and startup tests. Isolated DBs/mocked providers."""
import asyncio
import json
import os
import ssl
import socket
import threading
from datetime import timedelta
from unittest.mock import Mock
import httpx
import pytest
from cryptography.fernet import Fernet
from fastapi import FastAPI,Request
from fastapi.testclient import TestClient
from sqlalchemy import create_engine,select,func
from sqlalchemy.orm import sessionmaker
from test_workflows import client,login
from app.settings import validate_production,public_url,trusted_hosts
from app.deployment_security import configure_security,client_identity
from app.database import Base
from app.models import User,EmailOutbox,utcnow,Admission,Enrollment
from app import mail_service,email_worker
from app.opportunistic_mail import OpportunisticMailer
from app.tls import mysql_connect_args
from sqlalchemy.engine import make_url
from scripts.tls_test_support import create_tls_material


def render_env(monkeypatch,tmp_path):
    paths=create_tls_material(tmp_path)
    values={'APP_ENV':'production','DEPLOYMENT_PLATFORM':'render','RENDER':'true','RENDER_SERVICE_ID':'synthetic-service',
            'RENDER_EXTERNAL_HOSTNAME':'nexora-test.onrender.com','RENDER_EXTERNAL_URL':'https://nexora-test.onrender.com',
            'DATABASE_URL':'mysql+pymysql://synthetic:synthetic@db.synthetic.aivencloud.com:3306/defaultdb',
            'MYSQL_SSL_CA':str(paths['ca.pem']),'SESSION_SECURE':'true','MAIL_ENCRYPTION_KEY':Fernet.generate_key().decode(),
            'EMAIL_MODE':'brevo','EMAIL_ENABLED':'true','BREVO_API_KEY':'SYNTHETIC_TEST_KEY',
            'MAIL_FROM_EMAIL':'owner@example.com','ADMISSIONS_ADMIN_EMAIL':'owner@example.com',
            'EMAIL_RECIPIENT_ALLOWLIST':'owner@example.com,applicant@example.com','EMAIL_PROCESSING':'opportunistic'}
    for key,value in values.items():monkeypatch.setenv(key,value)
    for key in ('PUBLIC_BASE_URL','TRUSTED_HOSTS','TRUSTED_PROXY_CIDRS'):monkeypatch.delenv(key,raising=False)
    return paths


def test_render_configuration_uses_metadata_without_fake_railway_vars(monkeypatch,tmp_path):
    render_env(monkeypatch,tmp_path)
    monkeypatch.delenv('RAILWAY_ENVIRONMENT_ID',raising=False);monkeypatch.delenv('TRUST_RAILWAY_PROXY',raising=False)
    validate_production()
    assert public_url()=='https://nexora-test.onrender.com'
    assert trusted_hosts()==['nexora-test.onrender.com']


@pytest.mark.parametrize('key,value',[
    ('RENDER','false'),('RENDER_SERVICE_ID',''),('RENDER_EXTERNAL_HOSTNAME','attacker.example.com'),
    ('DATABASE_URL','mysql://user:synthetic@localhost/nexora_cms'),('MYSQL_SSL_CA','/missing/ca.pem'),
    ('SESSION_SECURE','false'),('BREVO_API_KEY',''),('EMAIL_MODE','smtp'),('EMAIL_PROCESSING','worker'),
    ('TRUSTED_HOSTS','*'),('TRUSTED_PROXY_CIDRS','0.0.0.0/0'),('EMAIL_DRAIN_MAX_JOBS','1000'),
    ('EMAIL_DRAIN_BUDGET_SECONDS','1000'),('WEB_THREAD_TOKENS','40'),
])
def test_render_configuration_rejects_unsafe_values(monkeypatch,tmp_path,key,value):
    render_env(monkeypatch,tmp_path);monkeypatch.setenv(key,value)
    with pytest.raises(RuntimeError,match='Production configuration blocked'):validate_production()


def test_render_ignores_forwarded_headers_and_keeps_security(monkeypatch,tmp_path):
    render_env(monkeypatch,tmp_path)
    app=FastAPI();configure_security(app)
    @app.get('/api/identity')
    def identity(request:Request):return {'client':client_identity(request),'scheme':request.url.scheme}
    with TestClient(app,base_url='http://nexora-test.onrender.com') as c:
        result=c.get('/api/identity',headers={'X-Forwarded-For':'1.2.3.4','X-Real-IP':'8.8.8.8','X-Forwarded-Proto':'http','X-Forwarded-Host':'evil.invalid','CF-Connecting-IP':'9.9.9.9'})
        assert result.json()=={'client':'testclient','scheme':'https'}
        assert result.headers['cache-control']=='no-store'
        assert result.headers['strict-transport-security']=='max-age=31536000'
        assert c.get('/api/identity',headers={'Host':'evil.invalid'}).status_code==400


def test_explicit_proxy_networks_walk_from_right_not_spoofed_left(monkeypatch,tmp_path):
    render_env(monkeypatch,tmp_path);monkeypatch.setenv('TRUSTED_PROXY_CIDRS','10.20.0.0/16')
    app=FastAPI();configure_security(app)
    @app.get('/')
    def identity(request:Request):return {'client':client_identity(request)}
    with TestClient(app,base_url='https://nexora-test.onrender.com',client=('10.20.1.2',12345)) as c:
        assert c.get('/',headers={'X-Forwarded-For':'1.2.3.4, 203.0.113.10, 10.20.2.3'}).json()['client']=='203.0.113.10'
        assert c.get('/',headers={'X-Forwarded-For':'malformed'}).json()['client']=='10.20.1.2'


def test_tls_rejects_missing_ca_and_disabled_verification(tmp_path):
    url=make_url('mysql+pymysql://synthetic:synthetic@db.synthetic.aivencloud.com/defaultdb')
    with pytest.raises(RuntimeError):mysql_connect_args(url,require_tls=True,environ={})
    paths=create_tls_material(tmp_path)
    for key in ('ssl_verify_cert','ssl_verify_identity'):
        with pytest.raises(RuntimeError):mysql_connect_args(url.update_query_dict({key:'false'}),True,{'MYSQL_SSL_CA':str(paths['ca.pem'])})
    context=mysql_connect_args(url,True,{'MYSQL_SSL_CA':str(paths['ca.pem'])})['ssl']
    assert context.verify_mode==ssl.CERT_REQUIRED and context.check_hostname


@pytest.mark.parametrize('hostname,success',[('db.synthetic.aivencloud.com',True),('wrong.example.com',False)])
def test_real_tls_handshake_verifies_hostname(tmp_path,hostname,success):
    paths=create_tls_material(tmp_path)
    server_ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);server_ctx.load_cert_chain(paths['server.pem'],paths['server-key.pem'])
    listener=socket.socket();listener.bind(('127.0.0.1',0));listener.listen(1);listener.settimeout(5)
    port=listener.getsockname()[1]
    def serve():
        try:
            connection,_=listener.accept()
            try:
                with server_ctx.wrap_socket(connection,server_side=True) as tls:tls.sendall(b'ok')
            except ssl.SSLError:connection.close()
        finally:listener.close()
    thread=threading.Thread(target=serve,daemon=True);thread.start()
    context=mysql_connect_args(make_url('mysql+pymysql://user:synthetic@db.synthetic.aivencloud.com/db'),True,{'MYSQL_SSL_CA':str(paths['ca.pem'])})['ssl']
    if success:
        with socket.create_connection(('127.0.0.1',port),timeout=3) as raw:
            with context.wrap_socket(raw,server_hostname=hostname) as tls:assert tls.recv(2)==b'ok'
    else:
        with socket.create_connection(('127.0.0.1',port),timeout=3) as raw:
            with pytest.raises(ssl.SSLCertVerificationError):context.wrap_socket(raw,server_hostname=hostname)
    thread.join(timeout=5);assert not thread.is_alive()


def prepare_brevo_job(client,monkeypatch):
    monkeypatch.setenv('EMAIL_MODE','brevo');monkeypatch.setenv('EMAIL_ENABLED','true')
    monkeypatch.setenv('BREVO_API_KEY','SYNTHETIC_TEST_KEY')
    monkeypatch.setenv('MAIL_FROM_EMAIL','owner@example.com');monkeypatch.setenv('ADMISSIONS_ADMIN_EMAIL','owner@example.com')
    monkeypatch.setenv('EMAIL_RECIPIENT_ALLOWLIST','owner@example.com,applicant@example.com')
    with client.factory() as db:
        mail_service.queue(db,'synthetic-api','applicant@example.com','inquiry_received',{'name':'Synthetic Applicant','reference':'SYNTHETIC'})
        db.commit()


def mock_http(monkeypatch,handler):
    original=httpx.Client
    monkeypatch.setattr(mail_service.httpx,'Client',lambda **kwargs:original(transport=httpx.MockTransport(handler),**kwargs))


@pytest.mark.parametrize('status,body,expected',[(201,{'messageId':'synthetic-id'},'SENT'),(503,{'message':'PRIVATE PROVIDER VALUE'},'QUEUED'),(401,{'message':'PRIVATE API KEY'},'FAILED'),(429,{},'QUEUED'),(201,{},'QUEUED')])
def test_brevo_transport_states_and_sanitized_failures(client,monkeypatch,status,body,expected):
    prepare_brevo_job(client,monkeypatch)
    calls=[]
    def handler(request):
        calls.append(request)
        assert str(request.url)=='https://api.brevo.com/v3/smtp/email'
        assert request.headers['api-key']=='SYNTHETIC_TEST_KEY'
        payload=json.loads(request.content)
        assert payload['htmlContent'] and payload['textContent'] and payload['headers']['IdempotencyKey']
        return httpx.Response(status,json=body,headers={'Retry-After':'120'})
    mock_http(monkeypatch,handler)
    assert email_worker.process_one(client.factory)
    with client.factory() as db:
        row=db.scalar(select(EmailOutbox));assert row.status==expected
        assert 'PRIVATE' not in (row.last_error or '')
        if status==429:assert row.available_at>utcnow()+timedelta(seconds=100)
    assert len(calls)==1


def test_brevo_idempotency_key_is_stable_after_interrupted_response(client,monkeypatch):
    prepare_brevo_job(client,monkeypatch);keys=[]
    def handler(request):
        keys.append(json.loads(request.content)['headers']['IdempotencyKey'])
        if len(keys)==1:raise httpx.ReadTimeout('PRIVATE RESPONSE DATA')
        return httpx.Response(400,json={'code':'duplicate_parameter','message':'Email for the idempotency key has already been processed'})
    mock_http(monkeypatch,handler)
    assert email_worker.process_one(client.factory)
    with client.factory() as db:db.get(EmailOutbox,1).available_at=utcnow()-timedelta(seconds=2);db.commit()
    assert email_worker.process_one(client.factory)
    assert keys[0]==keys[1]
    with client.factory() as db:assert db.get(EmailOutbox,1).status=='SENT'


def test_brevo_enforces_allowlist_before_http(client,monkeypatch):
    prepare_brevo_job(client,monkeypatch);monkeypatch.setenv('EMAIL_RECIPIENT_ALLOWLIST','owner@example.com')
    transport=Mock();monkeypatch.setattr(mail_service.httpx,'Client',transport)
    email_worker.process_one(client.factory);transport.assert_not_called()
    with client.factory() as db:assert db.get(EmailOutbox,1).status=='FAILED'


def test_opportunistic_batch_is_single_flight_bounded_and_not_a_loop(monkeypatch):
    monkeypatch.setenv('EMAIL_ENABLED','true');monkeypatch.setenv('EMAIL_DRAIN_MAX_JOBS','2')
    entered=threading.Event();release=threading.Event();calls=[]
    def process(factory):
        calls.append(1);entered.set();assert release.wait(3);return True
    monkeypatch.setattr(email_worker,'process_one',process)
    async def scenario():
        controller=OpportunisticMailer(None)
        assert controller.kick()
        while not entered.is_set():await asyncio.sleep(.01)
        assert not controller.kick()
        release.set();await controller.task
        assert len(calls)==2 and not controller.kick()
        await asyncio.sleep(.02);assert len(calls)==2
        await controller.close();assert not controller.kick()
    asyncio.run(scenario())


def test_requests_kick_mail_without_processing_on_health_or_assets(monkeypatch):
    app=FastAPI();configure_security(app);processor=Mock();app.state.email_processor=processor
    @app.get('/api/health')
    @app.get('/assets/example')
    @app.get('/admissions')
    def get():return {'ok':True}
    with TestClient(app) as browser:
        browser.get('/api/health');browser.get('/assets/example');processor.kick.assert_not_called()
        browser.get('/admissions');processor.kick.assert_called_once()


def test_bootstrap_from_hash_is_once_only_and_preserves_changed_password(monkeypatch,tmp_path):
    from app.bootstrap_admin import bootstrap_environment
    from app.security import passwords
    engine=create_engine('sqlite:///'+str(tmp_path/'bootstrap.db'));Base.metadata.create_all(engine);factory=sessionmaker(engine)
    original=passwords.hash('Synthetic-admin-password-123')
    for key,value in {'BOOTSTRAP_ADMIN_ENABLED':'true','BOOTSTRAP_ADMIN_NAME':'Private Synthetic Admin','BOOTSTRAP_ADMIN_EMAIL':'owner@example.com','BOOTSTRAP_ADMIN_PASSWORD_HASH':original,'EMAIL_RECIPIENT_ALLOWLIST':'owner@example.com'}.items():monkeypatch.setenv(key,value)
    assert bootstrap_environment(factory)
    changed=passwords.hash('Changed-admin-password-456')
    with factory() as db:db.scalar(select(User)).password_hash=changed;db.commit()
    monkeypatch.delenv('BOOTSTRAP_ADMIN_PASSWORD_HASH');monkeypatch.setenv('BOOTSTRAP_ADMIN_ENABLED','false')
    assert not bootstrap_environment(factory)
    with factory() as db:
        assert db.scalar(select(func.count()).select_from(User))==1
        assert db.scalar(select(User.password_hash))==changed


def test_render_startup_requires_production_and_migrates_before_bootstrap(monkeypatch,tmp_path):
    import sys,uvicorn
    from app import runtime,migrate,bootstrap_admin
    render_env(monkeypatch,tmp_path);events=[]
    monkeypatch.setattr(sys,'argv',['runtime','render-web'])
    monkeypatch.setattr(migrate,'upgrade',lambda:events.append('migration'))
    monkeypatch.setattr(bootstrap_admin,'bootstrap_environment',lambda factory:events.append('bootstrap'))
    monkeypatch.setattr(uvicorn,'run',lambda *args,**kwargs:events.append('web'))
    runtime.main();assert events==['migration','bootstrap','web']
    monkeypatch.setenv('APP_ENV','development');events.clear()
    with pytest.raises(SystemExit):runtime.main()
    assert not events


def test_public_admission_survives_brevo_outage_and_later_drains(client,monkeypatch):
    monkeypatch.setenv('EMAIL_MODE','brevo');monkeypatch.setenv('EMAIL_ENABLED','true')
    monkeypatch.setenv('BREVO_API_KEY','SYNTHETIC_TEST_KEY')
    monkeypatch.setenv('MAIL_FROM_EMAIL','owner@example.com');monkeypatch.setenv('ADMISSIONS_ADMIN_EMAIL','owner@example.com')
    monkeypatch.setenv('EMAIL_RECIPIENT_ALLOWLIST','owner@example.com,applicant@example.com')
    state={'status':503}
    mock_http(monkeypatch,lambda request:httpx.Response(state['status'],json={'messageId':'synthetic','message':'PRIVATE PROVIDER DETAIL'}))
    response=client.post('/api/admissions',json={'name':'Synthetic Applicant','email':'applicant@example.com','phone':'9876543210','programme_id':1})
    assert response.status_code==201
    controller=OpportunisticMailer(client.factory)
    asyncio.run(controller.run())
    with client.factory() as db:
        assert db.scalar(select(func.count()).select_from(Admission))==1
        assert db.scalar(select(func.count()).select_from(User))==3
        jobs=db.scalars(select(EmailOutbox)).all();assert len(jobs)==2
        assert all(j.status=='QUEUED' and j.attempts==1 for j in jobs)
        for job in jobs:job.available_at=utcnow()-timedelta(seconds=2)
        db.commit()
    state['status']=201;asyncio.run(controller.run())
    with client.factory() as db:
        assert all(j.status=='SENT' and j.delivery_mode=='brevo' for j in db.scalars(select(EmailOutbox)))
        assert db.scalar(select(func.count()).select_from(Admission))==1


def test_tls_rejects_a_server_signed_by_untrusted_ca(tmp_path):
    paths=create_tls_material(tmp_path/'server')
    other=create_tls_material(tmp_path/'other')
    server_ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);server_ctx.load_cert_chain(paths['server.pem'],paths['server-key.pem'])
    listener=socket.socket();listener.bind(('127.0.0.1',0));listener.listen(1);listener.settimeout(5)
    port=listener.getsockname()[1]
    def serve():
        try:
            connection,_=listener.accept()
            try:
                with server_ctx.wrap_socket(connection,server_side=True) as tls:tls.sendall(b'ok')
            except ssl.SSLError:connection.close()
        finally:listener.close()
    thread=threading.Thread(target=serve,daemon=True);thread.start()
    context=mysql_connect_args(make_url('mysql+pymysql://user:synthetic@db.synthetic.aivencloud.com/db'),True,{'MYSQL_SSL_CA':str(other['ca.pem'])})['ssl']
    with socket.create_connection(('127.0.0.1',port),timeout=3) as raw:
        with pytest.raises(ssl.SSLCertVerificationError):context.wrap_socket(raw,server_hostname='db.synthetic.aivencloud.com')
    thread.join(timeout=5);assert not thread.is_alive()


def test_environment_bootstrap_refuses_existing_nonadmin_data(monkeypatch,tmp_path):
    from app.bootstrap_admin import bootstrap_environment
    engine=create_engine('sqlite:///'+str(tmp_path/'existing.db'));Base.metadata.create_all(engine);factory=sessionmaker(engine)
    with factory() as db:db.add(User(name='Synthetic Existing',email='owner@example.com',role='faculty',password_hash='UNCHANGED_SYNTHETIC_HASH'));db.commit()
    monkeypatch.setenv('BOOTSTRAP_ADMIN_ENABLED','true')
    with pytest.raises(RuntimeError,match='empty user database'):bootstrap_environment(factory)
    with factory() as db:
        assert db.scalar(select(func.count()).select_from(User))==1
        user=db.scalar(select(User));assert user.role=='faculty' and user.password_hash=='UNCHANGED_SYNTHETIC_HASH'


def test_https_daily_budget_delays_job_without_spending_attempt(client,monkeypatch):
    from app.security import rate_limit
    prepare_brevo_job(client,monkeypatch);monkeypatch.setenv('EMAIL_SENDS_PER_DAY','1')
    with client.factory() as db:rate_limit(db,'email_send_daily',utcnow().date().isoformat(),1,86400)
    transport=Mock();monkeypatch.setattr(mail_service.httpx,'Client',transport)
    email_worker.process_one(client.factory);transport.assert_not_called()
    with client.factory() as db:
        row=db.scalar(select(EmailOutbox));assert row.status=='QUEUED' and row.attempts==0


def test_inline_ca_supports_initial_render_setup_without_unverified_fallback(monkeypatch,tmp_path):
    paths=render_env(monkeypatch,tmp_path)
    monkeypatch.delenv('MYSQL_SSL_CA')
    monkeypatch.setenv('MYSQL_SSL_CA_PEM',paths['ca.pem'].read_text())
    validate_production()
    context=mysql_connect_args(make_url(os.environ['DATABASE_URL']),require_tls=True)['ssl']
    assert context.check_hostname and context.verify_mode==ssl.CERT_REQUIRED
    monkeypatch.setenv('MYSQL_SSL_CA',str(paths['ca.pem']))
    with pytest.raises(RuntimeError,match='Choose one'):mysql_connect_args(make_url(os.environ['DATABASE_URL']),require_tls=True)
