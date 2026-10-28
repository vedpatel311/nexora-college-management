"""Deployment checks never access Railway, GitHub, Gmail or local MySQL."""
import os
from datetime import timedelta
from pathlib import Path
from cryptography.fernet import Fernet
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, func
from sqlalchemy.orm import Session as DBSession
import pytest
from test_workflows import client, login
from app.settings import database_url, validate_production
from app.deployment_security import configure_security, client_identity
from app import mail_service, email_worker
from app.models import User, EmailOutbox, utcnow


def production_env(monkeypatch):
    values={'APP_ENV':'production','DATABASE_URL':'mysql://test-user:synthetic@mysql.railway.internal:3306/nexora_hosted_test',
            'PUBLIC_BASE_URL':'https://nexora-test.up.railway.app',
            'TRUSTED_HOSTS':'nexora-test.up.railway.app,healthcheck.railway.app',
            'TRUST_RAILWAY_PROXY':'true','RAILWAY_ENVIRONMENT_ID':'synthetic-environment',
            'SESSION_SECURE':'true','MAIL_ENCRYPTION_KEY':Fernet.generate_key().decode(),
            'EMAIL_MODE':'capture','EMAIL_ENABLED':'false','EMAIL_CAPTURE_DIR':'/data/mail-capture',
            'EMAIL_RECIPIENT_ALLOWLIST':'tester@example.com,admin@example.com'}
    for key,value in values.items():monkeypatch.setenv(key,value)
    return values


def test_mysql_variables_encode_password_without_logging():
    url=database_url({'MYSQLHOST':'mysql.railway.internal','MYSQLPORT':'3306','MYSQLUSER':'test',
                      'MYSQLPASSWORD':'SYNTHETIC-p@ss:/?#','MYSQLDATABASE':'nexora_hosted_test'})
    assert url.drivername=='mysql+pymysql' and url.password=='SYNTHETIC-p@ss:/?#'
    assert url.query['charset']=='utf8mb4'
    assert database_url({'DATABASE_URL':'mysql://test:synthetic@host/db'}).drivername=='mysql+pymysql'
    with pytest.raises(RuntimeError,match='Invalid database configuration'):
        database_url({'MYSQLHOST':'partial'})


def test_production_valid_configuration(monkeypatch):
    production_env(monkeypatch)
    validate_production()


@pytest.mark.parametrize('key,value',[
    ('PUBLIC_BASE_URL','http://localhost:8002'),('PUBLIC_BASE_URL','https://example.com/wrong-root'),
    ('TRUSTED_HOSTS','*'),('SESSION_SECURE','false'),('MAIL_ENCRYPTION_KEY',''),
    ('DATABASE_URL','mysql://test:synthetic@127.0.0.1/nexora_cms'),
    ('EMAIL_RECIPIENT_ALLOWLIST',''),('RAILWAY_ENVIRONMENT_ID',''),
    ('TRUST_RAILWAY_PROXY','false'),('EMAIL_CAPTURE_DIR','relative-path'),
])
def test_production_fails_closed(monkeypatch,key,value):
    production_env(monkeypatch);monkeypatch.setenv(key,value)
    with pytest.raises(RuntimeError,match='Production configuration blocked'):
        validate_production()


def test_hosts_proxy_origin_headers_and_request_limits(monkeypatch):
    production_env(monkeypatch)
    application=FastAPI()
    configure_security(application)
    @application.get('/api/identity')
    def identity(request:Request):return {'identity':client_identity(request),'scheme':request.url.scheme}
    @application.post('/api/echo')
    async def echo(request:Request):return {'size':len(await request.body())}
    with TestClient(application,base_url='https://nexora-test.up.railway.app') as browser:
        response=browser.get('/api/identity',headers={'X-Real-IP':'203.0.113.9','X-Forwarded-For':'spoofed','X-Forwarded-Proto':'https'})
        assert response.json()=={'identity':'203.0.113.9','scheme':'https'}
        assert response.headers['cache-control']=='no-store'
        assert response.headers['strict-transport-security']=='max-age=31536000'
        assert "script-src 'self'" in response.headers['content-security-policy']
        assert browser.get('/api/identity',headers={'Host':'attacker.invalid'}).status_code==400
        assert browser.get('/api/identity').status_code==503
        assert browser.post('/api/echo',content='x'*65537).status_code==413
        assert browser.post('/api/echo',content='small').json()=={'size':5}


def test_untrusted_proxy_headers_are_ignored_locally(monkeypatch):
    monkeypatch.delenv('TRUST_RAILWAY_PROXY',raising=False)
    application=FastAPI();configure_security(application)
    @application.get('/')
    def index(request:Request):return {'identity':client_identity(request)}
    with TestClient(application) as browser:
        assert browser.get('/',headers={'X-Real-IP':'203.0.113.9','X-Forwarded-For':'203.0.113.8'}).json()['identity']=='testclient'


def test_secure_cookie_and_production_origin(client,monkeypatch):
    monkeypatch.setenv('SESSION_SECURE','true')
    response=client.post('/api/auth/login',json={'email':'student@nexora.test','password':'Test-password-123'})
    assert response.status_code==200
    cookie=response.headers['set-cookie']
    assert 'Secure' in cookie and 'HttpOnly' in cookie and 'SameSite=lax' in cookie
    monkeypatch.setenv('APP_ENV','production');monkeypatch.setenv('PUBLIC_BASE_URL','https://nexora-test.up.railway.app')
    response=client.post('/api/auth/login',headers={'Origin':'http://testserver'},json={'email':'student@nexora.test','password':'Test-password-123'})
    assert response.status_code==403


def test_sitewide_form_limit(client,monkeypatch):
    monkeypatch.setenv('INQUIRY_GLOBAL_RATE_LIMIT','1')
    body={'name':'Synthetic Tester','email':'test@example.com','message':'Test inquiry body.'}
    assert client.post('/api/enquiries',json=body).status_code==201
    assert client.post('/api/enquiries',json=body).status_code==429


def test_test_allowlist_blocks_smtp_before_connect(client,monkeypatch):
    from unittest.mock import Mock
    import smtplib
    monkeypatch.setenv('EMAIL_RECIPIENT_ALLOWLIST','allowed@example.com')
    smtp=Mock();monkeypatch.setattr(smtplib,'SMTP',smtp)
    from types import SimpleNamespace
    cfg=mail_service.config();cfg.mode='smtp'
    with pytest.raises(mail_service.MailConfigurationError):
        mail_service.deliver(SimpleNamespace(recipient='outside@example.com'),cfg)
    smtp.assert_not_called()


def test_global_mail_budget_delays_without_consuming_attempts(client,monkeypatch):
    from app.security import rate_limit
    with client.factory() as db:
        mail_service.queue(db,'synthetic-budget','tester@example.com','inquiry_received',{'name':'Synthetic Tester','reference':'TEST'})
        db.commit();row=db.scalar(select(EmailOutbox));row.delivery_mode='smtp';db.commit()
        rate_limit(db,'smtp_send_global','site',1,3600)
    monkeypatch.setenv('EMAIL_SENDS_PER_HOUR','1')
    assert email_worker.process_one(client.factory)
    with client.factory() as db:
        row=db.scalar(select(EmailOutbox))
        assert row.status=='QUEUED' and row.attempts==0
        assert row.available_at>utcnow()+timedelta(minutes=50)


def test_bootstrap_creates_one_unique_admin_and_refuses_replacement():
    from app.database import Base
    from app.bootstrap_admin import create_admin
    engine=create_engine('sqlite://');Base.metadata.create_all(engine)
    with DBSession(engine) as db:
        create_admin(db,'Private Test Administrator','owner@example.com','Unique-test-admin-123')
        with pytest.raises(ValueError):create_admin(db,'Another','another@example.com','Different-test-admin-456')
        db.rollback()
        assert db.scalar(select(func.count()).select_from(User))==1
    engine.dispose()


def test_account_links_use_canonical_host_and_fragments(client,monkeypatch):
    monkeypatch.setenv('PUBLIC_BASE_URL','https://nexora-test.up.railway.app')
    from app.account_service import issue_token
    with client.factory() as db:
        for purpose,path in [('activation','activate'),('reset','reset-password')]:
            token,url=issue_token(db,db.get(User,3),purpose)
            assert url.startswith('https://nexora-test.up.railway.app/'+path+'#token=')
            assert '?' not in url and token.token_hash not in url


def test_migration_runner_preserves_records_and_does_not_seed(tmp_path,monkeypatch):
    from app import migrate
    from sqlalchemy import text
    engine=create_engine('sqlite:///'+str(tmp_path/'runner.db'))
    monkeypatch.setattr(migrate,'engine',engine)
    migrate.upgrade()
    with engine.begin() as db:
        assert db.scalar(text('SELECT COUNT(*) FROM users'))==0
        db.execute(text("INSERT INTO users(name,email,password_hash,role,active,created_at) VALUES ('Synthetic Existing','existing@example.com','SYNTHETIC HASH','faculty',1,CURRENT_TIMESTAMP)"))
    migrate.upgrade()
    with engine.connect() as db:
        assert db.scalar(text('SELECT COUNT(*) FROM users'))==1
        assert db.scalar(text("SELECT name FROM users WHERE email='existing@example.com'"))=='Synthetic Existing'
    engine.dispose()


def test_gitignore_excludes_private_artifacts_without_copying_them(tmp_path):
    import subprocess
    root=Path(__file__).resolve().parents[1]
    (tmp_path/'.gitignore').write_text((root/'.gitignore').read_text())
    subprocess.run(['git','init','--quiet',str(tmp_path)],check=True)
    private=['.env','.env.production','.demo-password','.venv/bin/python','.local/mail.key',
             'dumps/test.sql','backup.sql','backup.sql.gz','private.eml','private.key','test.db-wal']
    result=subprocess.run(['git','-C',str(tmp_path),'check-ignore','--stdin'],input='\n'.join(private)+'\n',text=True,capture_output=True)
    assert set(result.stdout.splitlines())==set(private)
    result=subprocess.run(['git','-C',str(tmp_path),'check-ignore','--stdin'],input='.env.example\n.env.production.example\nmysql_setup.sql\n',text=True,capture_output=True)
    assert result.stdout==''


def test_runtime_uses_existing_asgi_entrypoint_and_hosting_port(monkeypatch):
    import sys
    import uvicorn
    from unittest.mock import Mock
    from app import runtime
    monkeypatch.setenv('APP_ENV','development');monkeypatch.setenv('PORT','43127')
    monkeypatch.setattr(sys,'argv',['runtime','web'])
    run=Mock();monkeypatch.setattr(uvicorn,'run',run)
    runtime.main()
    assert run.call_args.args==('app.main:app',)
    config=run.call_args.kwargs
    assert config['host']=='0.0.0.0' and config['port']==43127
    assert config['workers']==1 and config['proxy_headers'] is False and config['access_log'] is False
