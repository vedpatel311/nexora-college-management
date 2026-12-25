"""Real-browser admissions journey against a temporary database, never a live site.

Applies the real migrations, then drives: public pages -> application -> admin
approval/rejection -> emailed activation link -> student login -> password reset,
plus contact inquiries and closing applications. Email is captured to disk only.

Optional tooling: pip install -r requirements-browser.txt; python -m playwright install chromium
Run: python -m scripts.verify_admissions_browser [--chrome /path/to/chrome] [--screenshots DIR]
     --database-url uses an EMPTY local disposable MySQL/TiDB database instead of SQLite.
"""
import argparse
import email
import os
import re
import secrets
import socket
import subprocess
import sys
import tempfile
import time
from email import policy
from pathlib import Path
import httpx

MAC_CHROME=Path('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome')
VIEWPORTS=((1440,1000,'desktop'),(768,1024,'tablet'),(390,844,'mobile'))
PUBLIC=('/','/about','/courses','/courses/bca','/courses/mca','/courses/bsc-it','/courses/msc-it','/admissions','/contact','/login','/forgot-password')


def run(chrome=None,screenshots=None,database_url=None):
    from playwright.sync_api import sync_playwright,expect
    from cryptography.fernet import Fernet
    with tempfile.TemporaryDirectory(prefix='nexora-admissions-ui-') as temporary:
        root=Path(temporary);capture=root/'capture'
        with socket.socket() as listener:
            listener.bind(('127.0.0.1',0));port=listener.getsockname()[1]
        base=f'http://127.0.0.1:{port}'
        # Explicit values win over .env, so no private database or SMTP account is used.
        os.environ.update({'DATABASE_URL':database_url or 'sqlite:///'+str(root/'browser.db'),'APP_ENV':'development','DEPLOYMENT_PLATFORM':'local',
            'EMAIL_MODE':'capture','EMAIL_ENABLED':'false','EMAIL_PROCESSING':'manual','EMAIL_CAPTURE_DIR':str(capture),
            'EMAIL_RECIPIENT_POLICY':'public','SMTP_HOST':'','SMTP_USERNAME':'','SMTP_PASSWORD':'','BREVO_API_KEY':'',
            'MAIL_FROM_EMAIL':'admissions@example.com','ADMISSIONS_ADMIN_EMAIL':'office@example.com',
            'MAIL_ENCRYPTION_KEY':Fernet.generate_key().decode(),'SESSION_SECURE':'false',
            'TRUSTED_HOSTS':'127.0.0.1,localhost','PUBLIC_BASE_URL':base})
        from app.database import engine,SessionLocal
        from sqlalchemy import inspect
        assert engine.dialect.name=='sqlite' or (database_url and engine.url.host=='127.0.0.1' and not inspect(engine).get_table_names()),'Refusing a non-local or non-empty database'
        from app import models
        from app.email_worker import process_one
        from app.migrate import upgrade
        from app.security import passwords
        upgrade()
        admin_password='Synthetic-admin-'+secrets.token_urlsafe(16)+'9'
        first_password='Synthetic-first-'+secrets.token_urlsafe(16)+'9'
        second_password='Synthetic-second-'+secrets.token_urlsafe(16)+'9'
        with SessionLocal.begin() as db:
            db.add(models.User(name='SYNTHETIC Administrator',email='browser-admin@example.com',role='admin',password_hash=passwords.hash(admin_password)))

        def mail(recipient,subject):
            """Deliver queued jobs to disk and return the newest matching message body."""
            while process_one():pass
            for path in sorted(capture.glob('*.eml'),key=lambda p:p.stat().st_mtime_ns,reverse=True):
                message=email.message_from_bytes(path.read_bytes(),policy=policy.default)
                if message['To']==recipient and subject in message['Subject']:return message.get_body(('plain',)).get_content()
            raise AssertionError(f'No captured "{subject}" email')
        def link(body):return re.search(r'https?://\S+#token=\S+',body).group(0)

        log=open(root/'server.log','wb')
        server=subprocess.Popen([sys.executable,'-m','uvicorn','app.main:app','--host','127.0.0.1','--port',str(port),'--no-access-log'],stdout=log,stderr=log)
        try:
            for _ in range(100):
                try:
                    if httpx.get(base+'/api/health',timeout=1).status_code==200:break
                except httpx.HTTPError:pass
                if server.poll() is not None:break
                time.sleep(.2)
            else:raise RuntimeError('Temporary server did not become ready')
            if server.poll() is not None:raise RuntimeError((root/'server.log').read_text()[-2000:])
            with sync_playwright() as p:
                executable=chrome or (str(MAC_CHROME) if MAC_CHROME.exists() else None)
                browser=p.chromium.launch(headless=True,**({'executable_path':executable} if executable else {}))
                problems=[]
                def new_page():
                    page=browser.new_context(viewport={'width':1440,'height':1000}).new_page()
                    page.set_default_timeout(10000)
                    page.on('pageerror',lambda error:problems.append(f'{page.url}: {error}'))
                    page.on('response',lambda r:problems.append(f'{r.status} {r.url}') if r.status>=500 or (r.status==404) else None)
                    return page
                def shot(page,name):
                    if screenshots:
                        Path(screenshots).mkdir(parents=True,exist_ok=True)
                        page.screenshot(path=str(Path(screenshots)/(name+'.png')),full_page=True)
                def fits(page,name):
                    for width,height,label in VIEWPORTS:
                        page.set_viewport_size({'width':width,'height':height})
                        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1'),f'{name} overflows at {label}'
                        shot(page,f'{name}-{label}')
                    page.set_viewport_size({'width':1440,'height':1000})
                def login(page,role,username,password):
                    page.goto(base+'/login');page.locator('[name=role]').select_option(role)
                    page.locator('[name=username]').fill(username);page.locator('[name=password]').fill(password)
                    page.get_by_role('button',name='Login',exact=True).click()

                # 1. Every public page renders, fits three viewports, and has working links/images.
                visitor=new_page();links=set()
                for path in PUBLIC:
                    assert visitor.goto(base+path,wait_until='networkidle').status==200,path
                    links|=set(visitor.eval_on_selector_all('a[href^="/"]','nodes=>nodes.map(n=>n.getAttribute("href").split("#")[0])'))
                    visitor.evaluate('for(const i of document.images)i.loading="eager"');visitor.wait_for_load_state('networkidle')
                    assert not visitor.evaluate('[...document.images].filter(i=>!i.complete||!i.naturalWidth).map(i=>i.src)'),f'Broken image on {path}'
                    fits(visitor,'public'+(path.replace('/','-') if path!='/' else '-home'))
                for href in sorted(links-{''}):assert httpx.get(base+href,follow_redirects=True).status_code==200,f'Broken link {href}'
                print('PASS public pages, links, images, responsive layout')

                # 2. Apply Now carries the course; validation, success and duplicates behave.
                message=visitor.locator('#application-message')
                def apply(name,address,phone,course):
                    visitor.goto(base+'/courses/'+course)
                    visitor.locator(f'main a[href="/admissions?course={course}"]').first.click()
                    expect(visitor.locator('#application-form button')).to_be_enabled()
                    assert visitor.locator('[name=course_id]').evaluate('n=>n.selectedOptions[0].text').strip(),'Course not preselected'
                    assert visitor.locator('[name=course_id]').input_value(),'Course not preselected'
                    for field,value in (('name',name),('email',address),('phone',phone)):visitor.locator(f'#application-form [name={field}]').fill(value)
                    visitor.locator('#application-form button').click()
                apply('SYNTHETIC Applicant One','applicant-one@example.com','12345678','bca')
                expect(message).to_contain_text('valid 10-digit mobile number')
                visitor.locator('[name=phone]').fill('9876543210');visitor.locator('#application-form button').click()
                expect(message).to_contain_text('Application received.')
                reference=re.search(r'NEX-APP-[\w-]+-\d{5}',message.inner_text()).group(0);shot(visitor,'application-received')
                expect(message).to_have_class('form-message success')
                apply('SYNTHETIC Someone Else','applicant-one@example.com','9876543210','mca')
                expect(message).to_contain_text('already recorded')
                apply('SYNTHETIC <img src=x onerror=window.__xss=1>','applicant-two@example.com','9876543211','msc-it')
                expect(message).to_contain_text('Application received.')
                assert reference in mail('applicant-one@example.com','Application Received')
                assert 'Reference: NEX-APP-' in mail('office@example.com','New Admission Application')
                print('PASS application form, validation, duplicate protection, acknowledgement')

                # 3. Admin reviews: search, approve once, reject with a message.
                staff=new_page();login(staff,'admin','browser-admin@example.com','Wrong-password-123')
                expect(staff.locator('#login-message')).to_contain_text('Invalid')
                login(staff,'admin','browser-admin@example.com',admin_password);staff.wait_for_url('**/portal/admin')
                expect(staff.locator('#staff-dashboard')).to_contain_text('SYNTHETIC Applicant One');fits(staff,'admin-dashboard')
                staff.on('dialog',lambda d:d.accept())
                staff.goto(base+'/portal/admin/admissions')
                expect(staff.locator('#staff-table tbody tr')).to_have_count(2)
                assert staff.evaluate('window.__xss') is None,'Applicant name executed as HTML'
                fits(staff,'admin-admissions')
                staff.locator('#admission-filters [name=q]').fill(reference);staff.get_by_role('button',name='Apply Filters').click()
                expect(staff.locator('#staff-table tbody tr')).to_have_count(1)
                staff.get_by_role('button',name='Details').click()
                dialog=staff.locator('dialog.erp-detail-dialog');expect(dialog).to_contain_text(reference);fits(staff,'admin-review')
                dialog.get_by_role('button',name='Approve & Enroll').click()
                expect(dialog).to_contain_text('PENDING_ACTIVATION')
                student_id=re.search(r'NEX\d{8}',dialog.inner_text()).group(0)
                dialog.get_by_role('button',name='Resend Activation').click()
                expect(dialog.locator('#record-message')).to_contain_text('wait five minutes')
                dialog.get_by_role('button',name='Close').click()
                staff.locator('#admission-filters [name=q]').fill('applicant-two');staff.get_by_role('button',name='Apply Filters').click()
                expect(staff.locator('#staff-table tbody tr')).to_have_count(1)
                staff.get_by_role('button',name='Details').click();expect(dialog).to_contain_text('applicant-two@example.com')
                dialog.locator('#applicant-message').fill('SYNTHETIC seats are full')
                dialog.get_by_role('button',name='Reject').click()
                expect(dialog.locator('[data-decision]')).to_have_count(0)
                expect(dialog.locator('.record-facts')).to_contain_text('rejected')
                expect(staff.locator('#admission-counts')).to_contain_text(re.compile(r'0\s*Pending'))
                assert 'SYNTHETIC seats are full' in mail('applicant-two@example.com','Application Update')
                print('PASS admin search, approval/enrollment, resend cooldown, rejection')

                # 4. Activation link works once; the student signs in with the Student ID.
                student=new_page();approval=mail('applicant-one@example.com','Admission Approved');assert student_id in approval
                activation=link(approval)
                def set_password(page,url,password,confirm=None):
                    page.goto('about:blank');page.goto(url)
                    page.locator('[name=password]').fill(password);page.locator('[name=confirm_password]').fill(confirm or password)
                    page.get_by_role('button',name='Set Password').click()
                login(student,'student',student_id,first_password)
                expect(student.locator('#login-message')).to_contain_text('Invalid')
                set_password(student,activation,first_password,first_password+'x')
                expect(student.locator('#account-message')).to_contain_text('matching passwords');shot(student,'activation')
                student.locator('[name=confirm_password]').fill(first_password);student.get_by_role('button',name='Set Password').click()
                expect(student.locator('#account-message')).to_contain_text('Password saved');student.wait_for_url('**/login')
                set_password(student,activation,second_password)
                expect(student.locator('#account-message')).to_contain_text('invalid or expired')
                login(student,'student',student_id,first_password);student.wait_for_url('**/portal/student')
                fits(student,'student-portal');student.goto(base+'/portal/student/profile')
                expect(student.locator('main')).to_contain_text(student_id);fits(student,'student-profile')
                assert student.evaluate("fetch('/api/admin/admissions/search').then(r=>r.status)")==403,'Student reached admin data'
                assert visitor.evaluate("fetch('/api/admin/admissions/search').then(r=>r.status)")==401,'Anonymous visitor reached admin data'
                print('PASS activation, single-use link, Student ID login, role isolation')

                # 5. Forgotten password: old sessions and the old password stop working.
                reset=new_page();reset.goto(base+'/login');reset.get_by_role('link',name='Forgot Password?').click()
                reset.locator('[name=email]').fill('applicant-one@example.com');reset.get_by_role('button',name='Request Reset Link').click()
                expect(reset.locator('#account-message')).to_contain_text('If an eligible account exists')
                set_password(reset,link(mail('applicant-one@example.com','Password Reset')),second_password)
                expect(reset.locator('#account-message')).to_contain_text('Password saved');reset.wait_for_url('**/login')
                assert student.evaluate("fetch('/api/auth/me').then(r=>r.status)")==401,'Reset kept an old session'
                login(reset,'student','applicant-one@example.com',first_password);expect(reset.locator('#login-message')).to_contain_text('Invalid')
                login(reset,'student','applicant-one@example.com',second_password);reset.wait_for_url('**/portal/student')
                print('PASS password reset and session revocation')

                # 6. Contact inquiry reaches the admin and can be resolved.
                visitor.goto(base+'/contact')
                for field,value in (('name','SYNTHETIC Visitor'),('email','visitor@example.com'),('subject','Fees'),('message','SYNTHETIC question about the fee schedule')):
                    visitor.locator(f'#contact-form [name={field}]').fill(value)
                visitor.locator('#contact-form button').click();expect(visitor.locator('#contact-status')).to_contain_text('Message received.')
                staff.goto(base+'/portal/admin/enquiries');staff.get_by_role('button',name='Details').click()
                dialog=staff.locator('dialog.erp-detail-dialog');dialog.locator('[name=status]').select_option('resolved')
                dialog.get_by_role('button',name='Update Inquiry').click();expect(dialog.locator('.record-facts')).to_contain_text('resolved')
                print('PASS contact inquiry')

                # 7. Closing one course removes it from the form; remaining admin tools load.
                staff.goto(base+'/portal/admin/courses');form=staff.locator('#staff-form form')
                expect(form.locator('[name=introduction]')).not_to_have_value('')
                form.locator('[name=accepts_applications]').select_option('false');form.get_by_role('button',name='Save Course Information').click()
                expect(form.locator('.form-status')).to_have_text('Saved successfully.')
                visitor.goto(base+'/admissions?course=bca');expect(visitor.locator('#application-form button')).to_be_enabled()
                expect(visitor.locator('[name=course_id] option')).to_have_count(4);assert visitor.locator('[name=course_id]').input_value()==''
                for section in ('students','email-outbox','notifications','admission-cycles'):
                    staff.goto(base+'/portal/admin/'+section,wait_until='networkidle')
                    expect(staff.locator('#staff-table table')).to_be_visible();assert not staff.locator('#page-status').inner_text().strip(),section
                    fits(staff,'admin-'+section)
                staff.locator('#logout').click();staff.wait_for_url('**/login')
                staff.goto(base+'/portal/admin/admissions');staff.wait_for_url('**/login')
                print('PASS course closing, admin tools, logout')
                assert not problems,'Browser/server problems: '+'; '.join(problems[:8])
                browser.close()
            print('PASS: complete admissions journey in a real browser; no email left this machine.')
        finally:
            server.terminate()
            try:server.wait(timeout=10)
            except subprocess.TimeoutExpired:server.kill();server.wait()
            log.close();engine.dispose()


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--chrome');parser.add_argument('--screenshots');parser.add_argument('--database-url');args=parser.parse_args()
    run(args.chrome,args.screenshots,args.database_url)
