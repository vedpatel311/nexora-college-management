"""Opt-in production image integration, using ONLY disposable Docker resources.

No .env loading, cloud credentials, local MySQL, paid service or external email.
"""
import argparse
import json
import os
import secrets
import subprocess
import tempfile
import time
from pathlib import Path
from urllib.parse import urlsplit,parse_qs
from cryptography.fernet import Fernet
from pwdlib import PasswordHash
import httpx
from scripts.tls_test_support import create_tls_material


def docker(*args,check=True):
    result=subprocess.run(['docker',*args],capture_output=True,text=True)
    if check and result.returncode:raise RuntimeError('Docker operation failed; inspect the disposable test container privately')
    return result.stdout.strip()


def expect(condition,label):
    if not condition:raise RuntimeError(label)


def wait_for(check,label,attempts=90):
    for _ in range(attempts):
        try:
            if check():return
        except Exception:pass
        time.sleep(1)
    raise RuntimeError(label)


def run(image):
    suffix=secrets.token_hex(5);network='nexora-test-'+suffix
    database='nexora-db-'+suffix;web='nexora-web-'+suffix
    created=[]
    with tempfile.TemporaryDirectory(prefix='nexora-render-test-') as temporary:
        root=Path(temporary);paths=create_tls_material(root/'tls')
        # Public test CA/server material inside an otherwise private temp parent.
        # MySQL's container UID must be able to read the synthetic TLS mount.
        (root/'tls').chmod(0o755)
        for path in paths.values():path.chmod(0o644)
        root_password=secrets.token_urlsafe(30);database_password=secrets.token_urlsafe(30)
        admin_password='Synthetic-admin-'+secrets.token_urlsafe(20)+'9'
        changed_password='Changed-admin-'+secrets.token_urlsafe(20)+'8'
        hasher=PasswordHash.recommended();mail_key=Fernet.generate_key()
        db_env=root/'mysql.env'
        db_env.write_text(f'MYSQL_ROOT_PASSWORD={root_password}\nMYSQL_DATABASE=nexora_ci\nMYSQL_USER=nexora_ci\nMYSQL_PASSWORD={database_password}\n')
        db_env.chmod(0o600)
        env={
            'APP_ENV':'production','DEPLOYMENT_PLATFORM':'render','RENDER':'true','RENDER_SERVICE_ID':'synthetic-local-container',
            'RENDER_EXTERNAL_HOSTNAME':'nexora-ci.onrender.com','RENDER_EXTERNAL_URL':'https://nexora-ci.onrender.com',
            'PORT':'10000','SESSION_SECURE':'true','DATABASE_URL':f'mysql+pymysql://nexora_ci:{database_password}@db.synthetic.aivencloud.com:3306/nexora_ci',
            'MAIL_ENCRYPTION_KEY':mail_key.decode(),
            'EMAIL_MODE':'brevo','EMAIL_ENABLED':'false','EMAIL_PROCESSING':'opportunistic','BREVO_API_KEY':'SYNTHETIC_NOT_A_PROVIDER_KEY',
            'MAIL_FROM_EMAIL':'owner@example.com','ADMISSIONS_ADMIN_EMAIL':'owner@example.com',
            'EMAIL_RECIPIENT_POLICY':'public',
            'BOOTSTRAP_ADMIN_ENABLED':'true','BOOTSTRAP_ADMIN_NAME':'Synthetic Private Admin',
            'BOOTSTRAP_ADMIN_EMAIL':'owner@example.com','BOOTSTRAP_ADMIN_PASSWORD_HASH':hasher.hash(admin_password)}
        app_env=root/'app.env';app_env.write_text(''.join(k+'='+v+'\n' for k,v in env.items()));app_env.chmod(0o600)
        try:
            docker('network','create',network)
            docker('run','--detach','--name',database,'--network',network,'--network-alias','db.synthetic.aivencloud.com',
                   '--memory','1g','--memory-swap','1g',
                   '--env-file',str(db_env),'--mount',f'type=bind,source={root/"tls"},target=/tls,readonly','mysql:8.4',
                   '--ssl-ca=/tls/ca.pem','--ssl-cert=/tls/server.pem','--ssl-key=/tls/server-key.pem','--require-secure-transport=ON')
            created.append(database)
            def db_ready():
                return subprocess.run(['docker','exec',database,'sh','-c',
                    'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" mysqladmin --protocol=tcp -h127.0.0.1 --ssl-mode=REQUIRED -uroot ping --silent'],capture_output=True).returncode==0
            wait_for(db_ready,'Disposable MySQL TLS startup timed out')
            print('PASS: disposable MySQL 8.4 with TLS required',flush=True)
            def sql(statement):
                return docker('exec',database,'sh','-c',
                    'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" mysql --batch --skip-column-names -uroot nexora_ci --execute "$1"','query',statement)
            docker('run','--detach','--name',web,'--network',network,'--env-file',str(app_env),
                   '--memory','512m','--memory-swap','512m','--cpus','0.1',
                   # Public synthetic CA, not a private key or user credential.
                   '--env','MYSQL_SSL_CA_PEM='+paths['ca.pem'].read_text(),
                   '--publish','127.0.0.1::10000',image,'python','-m','app.runtime','render-web')
            created.append(web)
            port=docker('port',web,'10000/tcp').split(':')[-1]
            with httpx.Client(base_url='http://127.0.0.1:'+port,headers={'Host':'nexora-ci.onrender.com'},timeout=15) as browser:
                wait_for(lambda:browser.get('/api/health').status_code==200,'Production image startup/readiness failed')
                expect(sql('SELECT COUNT(*) FROM users')=='1','Exactly one bootstrapped admin')
                expect(sql('SELECT version_num FROM alembic_version')=='0016','Expected migration head')
                docker('exec',web,'python','-c',"from pathlib import Path; assert not any(Path(p).exists() for p in ['/app/.env','/app/.demo-password','/app/.local/mail.key'])")
                for path in ('/','/courses/bca','/admissions','/assets/js/admissions.js'):
                    expect(browser.get(path).status_code==200,'Public route '+path)
                expect(browser.get('/docs').status_code==404,'Production docs disabled')
                print('PASS: production Render metadata, verified database TLS, migrations, private bootstrap and assets',flush=True)
                auth=browser.post('/api/auth/login',json={'email':'owner@example.com','password':admin_password})
                expect(auth.status_code==200,'Initial admin login')
                expect('Secure' in auth.headers['set-cookie'] and 'HttpOnly' in auth.headers['set-cookie'],'Secure session cookie')
                cookie=auth.headers['set-cookie'].split(';')[0]
                headers={'Cookie':cookie,'X-CSRF-Token':auth.json()['csrf_token'],'Origin':'https://nexora-ci.onrender.com'}
                course=browser.get('/api/admissions/options').json()['programmes'][0]
                body={'name':'Synthetic Docker Applicant','email':'applicant@example.com','phone':'9876543210','course_id':course['id']}
                first=browser.post('/api/admissions',headers={'Idempotency-Key':'synthetic-image'},json=body)
                expect(first.status_code==201,'Public admission persisted')
                expect(browser.post('/api/admissions',headers={'Idempotency-Key':'synthetic-image'},json=body).json()['reference']==first.json()['reference'],'Idempotent submission')
                rows=browser.get('/api/admin/admissions/search',headers=headers).json()['items']
                identifier=rows[0]['id']
                expect(browser.post(f'/api/admin/admissions/{identifier}/review',headers={'Cookie':cookie},json={'decision':'approved'}).status_code==403,'CSRF enforced')
                decision=browser.post(f'/api/admin/admissions/{identifier}/review',headers=headers,json={'decision':'approved'})
                expect(decision.status_code==200,'Atomic enrollment')
                expect(browser.post(f'/api/admin/admissions/{identifier}/review',headers=headers,json={'decision':'approved'}).json()['already_processed'],'Approval retry')
                expect(sql('SELECT COUNT(*) FROM enrollments')=='1','One enrollment')
                encrypted=sql("SELECT encrypted_payload FROM email_outbox WHERE template='admission_approved'")
                content=json.loads(Fernet(mail_key).decrypt(encrypted.encode()))
                link=next(line for line in content['text'].splitlines() if '#token=' in line)
                expect(link.startswith('https://nexora-ci.onrender.com/activate#token='),'Canonical activation URL')
                raw=parse_qs(urlsplit(link).fragment)['token'][0]
                password='Synthetic-student-'+secrets.token_urlsafe(18)+'7'
                setup={'token':raw,'password':password,'confirm_password':password}
                expect(browser.post('/api/auth/activate',json=setup).status_code==200,'Student activation')
                expect(browser.post('/api/auth/activate',json=setup).status_code==400,'Activation single use')
                student=browser.post('/api/auth/login',json={'username':decision.json()['student_id'],'password':password})
                expect(student.status_code==200,'Student ID login')
                student_cookie=student.headers['set-cookie'].split(';')[0]
                expect(browser.get('/api/dashboard/student',headers={'Cookie':student_cookie}).status_code==200,'Student dashboard')
                expect(browser.get('/api/dashboard/admin',headers={'Cookie':student_cookie}).status_code==403,'Student role isolation')
                expect(browser.get('/api/admin/notifications',headers=headers).json(),'Admin notification')
                expect(sql("SELECT COUNT(*) FROM email_outbox WHERE delivery_mode='brevo' AND status='QUEUED'")=='3','Durable queued email while sending disabled')
                directory=browser.get('/api/admin/students?q=applicant%40example.com',headers=headers)
                expect(directory.status_code==200 and directory.json()['total']==1,'MySQL student directory')
                profile=directory.json()['items'][0];student_id=profile['id']
                expect(profile['enrollment_no']==decision.json()['student_id'],'Original identifier preserved')
                correction={'expected_version':profile['version'],'reason':'Synthetic MySQL correction','academic_year':'2026-2027','batch':'2026','roll_number':'01','section':'A'}
                corrected=browser.post(f'/api/admin/students/{student_id}/enrollment',headers=headers,json=correction)
                expect(corrected.status_code==200,'MySQL academic correction')
                expect(browser.post(f'/api/admin/students/{student_id}/enrollment',headers=headers,json=correction).status_code==409,'MySQL stale edit rejected')
                student_headers={'Cookie':student_cookie,'X-CSRF-Token':student.json()['csrf_token'],'Origin':'https://nexora-ci.onrender.com'}
                contact={'expected_version':corrected.json()['version'],'city':'Bharuch'}
                expect(browser.post('/api/student/profile/contact',headers=student_headers,json=contact).status_code==200,'Owned MySQL contact update')
                expect(browser.post('/api/student/profile/contact',headers=student_headers,json={**contact,'semester':2}).status_code==422,'Protected student fields rejected')
                history=browser.get(f'/api/admin/students/{student_id}/history',headers=headers)
                expect(history.status_code==200 and history.json()['total']==3,'MySQL persistent student audit')
                expect(browser.get('/api/admin/students/export',headers=headers).status_code==200,'Authorized CSV export')
                expect(browser.get('/api/admin/students/export',headers=student_headers).status_code==403,'Student cannot bulk export')
                print('PASS: MySQL student directory, academic/contact updates, stale versions, audit and export permissions',flush=True)
                print('PASS: admissions, idempotency, CSRF, enrollment, encrypted activation, ID login, notifications and roles',flush=True)
                # Production public policy delivers to the saved applicant even
                # without a recipient allowlist. Provider HTTP is mocked here;
                # this is not a claim of real external delivery.
                docker('exec',web,'python','-c',"""
import httpx
from app import mail_service,email_worker
original=httpx.Client
calls=[]
def handler(request):
    import json
    calls.append(json.loads(request.content)['to'][0]['email'])
    return httpx.Response(201,json={'messageId':'synthetic-provider-acceptance'})
mail_service.httpx.Client=lambda **kwargs:original(transport=httpx.MockTransport(handler),**kwargs)
import os
os.environ['EMAIL_ENABLED']='true'
assert os.environ['EMAIL_RECIPIENT_POLICY']=='public'
assert not os.getenv('EMAIL_RECIPIENT_ALLOWLIST')
for _ in range(3):assert email_worker.process_one()
assert calls==['applicant@example.com','owner@example.com','applicant@example.com']
""")
                expect(sql("SELECT COUNT(*) FROM email_outbox WHERE status='SENT'")=='3','Public policy provider-acceptance simulation')
                print('PASS: public saved-recipient delivery without allowlist (mocked HTTPS provider)',flush=True)
                # Change only this disposable admin password. A restart must not
                # restore the stale bootstrap hash still present in environment.
                sql("UPDATE users SET password_hash='"+hasher.hash(changed_password)+"' WHERE email='owner@example.com'")
                docker('restart',web)
                # Docker may reassign an automatically published host port on
                # restart. The service's internal PORT remains unchanged.
                restarted_port=docker('port',web,'10000/tcp').split(':')[-1]
                browser.base_url='http://127.0.0.1:'+restarted_port
                wait_for(lambda:browser.get('/api/health').status_code==200,'Restart readiness failed')
                expect(browser.post('/api/auth/login',json={'email':'owner@example.com','password':changed_password}).status_code==200,'Bootstrap never resets changed password')
                expect(sql('SELECT COUNT(*) FROM users')=='2','Restart preserved accounts')
                expect(sql('SELECT COUNT(*) FROM enrollments')=='1','Restart preserved enrollment')
                print('PASS: repeated migration/bootstrap and persistence across web restart; no account reset',flush=True)
                # A second database inside this disposable container tests a
                # populated 0015 -> 0016 upgrade. No local or hosted DB is used.
                sql('CREATE DATABASE nexora_legacy_ci')
                sql("GRANT ALL ON nexora_legacy_ci.* TO 'nexora_ci'@'%'")
                docker('exec',web,'python','-c',"""
from sqlalchemy import create_engine,text
from alembic import command
from app.database import engine,connect_args
from app.migrate import alembic_config
legacy=create_engine(engine.url.set(database='nexora_legacy_ci'),connect_args=connect_args,hide_parameters=True)
with legacy.connect() as connection:
    cfg=alembic_config();cfg.attributes['connection']=connection
    command.upgrade(cfg,'0015')
    connection.execute(text("INSERT INTO users(id,name,email,password_hash,role,active,account_status,created_at) VALUES(1,'Synthetic legacy name','legacy@example.com','SYNTHETIC_LEGACY_HASH','student',1,'ACTIVE','2025-05-01')"))
    programme=connection.scalar(text("SELECT id FROM programmes WHERE code='BCA'"))
    connection.execute(text("INSERT INTO students(id,user_id,programme_id,enrollment_no,semester) VALUES(1,1,:programme,'PRESERVE-LEGACY-001',1)"),{'programme':programme})
    connection.execute(text("INSERT INTO admissions(reference,name,email,phone,programme_id,status,created_at,student_id) VALUES('SYN-LEGACY','Synthetic legacy name','legacy@example.com','+919000000000',:programme,'approved','2025-05-01',1)"),{'programme':programme})
    connection.commit()
    command.upgrade(cfg,'head');connection.commit()
    command.upgrade(cfg,'head');connection.commit()
    assert connection.scalar(text('SELECT enrollment_no FROM students'))=='PRESERVE-LEGACY-001'
    assert connection.scalar(text('SELECT password_hash FROM users'))=='SYNTHETIC_LEGACY_HASH'
    assert connection.scalar(text('SELECT first_name FROM students')) is None
    assert connection.scalar(text('SELECT student_id FROM admissions'))==1
    assert connection.scalar(text('SELECT COUNT(*) FROM email_outbox'))==0
    assert connection.scalar(text('SELECT version_num FROM alembic_version'))=='0016'
legacy.dispose()
""")
                print('PASS: populated MySQL legacy upgrade preserves account hash, enrollment number and admission link; repeated upgrade is safe',flush=True)

        finally:
            for name in reversed(created):docker('rm','--force',name,check=False)
            docker('network','rm',network,check=False)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--image',default='nexora-render-test');args=parser.parse_args()
    try:run(args.image)
    except Exception as exc:
        print('Image verification failed:',str(exc) if type(exc) is RuntimeError else type(exc).__name__)
        raise SystemExit(1) from None
