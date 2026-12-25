"""TiDB Cloud connection rules and locking differences; no network access."""
import ssl
from types import SimpleNamespace
import pytest
from sqlalchemy.dialects import mysql
from sqlalchemy.engine import make_url
from app import email_worker
from app.settings import validate_production
from app.tls import mysql_connect_args
from tests.test_render_free import render_env

HOST='gateway01.synthetic.prod.aws.tidbcloud.com'
URL=f'mysql+pymysql://synthetic.root:synthetic@{HOST}:4000/nexora'


def test_tidb_cloud_verifies_with_public_cas_and_ignores_stale_ca():
    for env in ({},{'MYSQL_SSL_CA_PEM':'STALE'},{'MYSQL_SSL_CA':'/missing/ca.pem'}):
        context=mysql_connect_args(make_url(URL),False,env)['ssl']
        assert context.verify_mode==ssl.CERT_REQUIRED and context.check_hostname and context.get_ca_certs()
    with pytest.raises(RuntimeError):mysql_connect_args(make_url(URL+'?ssl_verify_cert=false'),True,{})


@pytest.mark.parametrize('host,allowed',[(HOST,True),('tidbcloud.com.attacker.example',False),('eviltidbcloud.com',False)])
def test_render_accepts_only_tidb_cloud_hosts(monkeypatch,tmp_path,host,allowed):
    render_env(monkeypatch,tmp_path);monkeypatch.setenv('DATABASE_URL',URL.replace(HOST,host))
    if allowed:
        monkeypatch.delenv('MYSQL_SSL_CA');validate_production()
    else:
        with pytest.raises(RuntimeError,match='TiDB Cloud'):validate_production()


@pytest.mark.parametrize('version,skips',[('8.4.10',True),('8.0.11-TiDB-v8.5.3-serverless',False)])
def test_email_claim_never_uses_ignored_skip_locked_on_tidb(version,skips):
    statements=[]
    class Database:
        def __enter__(self):return self
        def __exit__(self,*_):return False
        def get_bind(self):return SimpleNamespace(dialect=SimpleNamespace(name='mysql'))
        def scalar(self,statement):
            sql=str(statement.compile(dialect=mysql.dialect()))
            if 'version()' in sql:return version
            statements.append(sql)
    assert email_worker.claim(SimpleNamespace(begin=Database)) is None
    assert 'FOR UPDATE' in statements[0] and ('SKIP LOCKED' in statements[0])==skips


@pytest.mark.parametrize('seconds,claimed',[(.9,True),(20,False)])
def test_just_queued_email_rounded_up_by_mysql_is_sent_immediately(tmp_path,seconds,claimed):
    from datetime import timedelta
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from app.database import Base
    from app.models import EmailOutbox,utcnow
    engine=create_engine('sqlite:///'+str(tmp_path/'queue.db'));Base.metadata.create_all(engine)
    factory=sessionmaker(bind=engine,expire_on_commit=False)
    with factory.begin() as db:
        db.add(EmailOutbox(event_key='synthetic',recipient='synthetic@example.com',template='password_reset',encrypted_payload='x',available_at=utcnow()+timedelta(seconds=seconds)))
    assert bool(email_worker.claim(factory))==claimed
    engine.dispose()
