"""Real-browser student UI checks against a temporary SQLite app, never a live site.

Optional tooling: pip install -r requirements-browser.txt; python -m playwright install chromium
Run: python -m scripts.verify_student_browser [--chrome /path/to/chrome]
"""
import argparse
import json
import os
import secrets
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
import httpx


def run(chrome=None):
    from playwright.sync_api import sync_playwright,expect
    from cryptography.fernet import Fernet
    with tempfile.TemporaryDirectory(prefix='nexora-student-ui-') as temporary:
        password='Synthetic-browser-'+secrets.token_urlsafe(24)+'9'
        env={'DATABASE_URL':'sqlite:///'+str(Path(temporary)/'browser.db'),'APP_ENV':'development',
            'EMAIL_MODE':'capture','EMAIL_ENABLED':'false','EMAIL_PROCESSING':'manual',
            'EMAIL_CAPTURE_DIR':str(Path(temporary)/'capture'),'MAIL_ENCRYPTION_KEY':Fernet.generate_key().decode(),
            'SESSION_SECURE':'false','TRUSTED_HOSTS':'127.0.0.1,localhost','PUBLIC_BASE_URL':'http://127.0.0.1',
            'DEPLOYMENT_PLATFORM':'local','LOGIN_RATE_LIMIT':'100','LOGIN_GLOBAL_RATE_LIMIT':'1000'}
        os.environ.update(env)
        # No .env values or existing application records are read into this DB.
        from app.database import Base,engine,SessionLocal
        from app import models
        from app.security import passwords
        Base.metadata.create_all(engine)
        encoded=passwords.hash(password)
        with SessionLocal.begin() as db:
            admin=models.User(name='SYNTHETIC Administrator',email='browser-admin@example.com',role='admin',password_hash=encoded)
            faculty=models.User(name='SYNTHETIC Faculty',email='browser-faculty@example.com',role='faculty',password_hash=encoded)
            programme=models.Programme(code='SYN-BCA',name='SYNTHETIC BCA',semesters=6)
            db.add_all([admin,faculty,programme]);db.flush()
            subject=models.Subject(programme_id=programme.id,code='SYN101',name='SYNTHETIC Subject',semester=1)
            db.add(subject);db.flush();db.add(models.FacultyAssignment(faculty_id=faculty.id,subject_id=subject.id))
            for number in range(1,32):
                user=models.User(name=f'SYNTHETIC Student {number:02d}',email=f'browser-student{number:02d}@example.com',role='student',password_hash=encoded)
                db.add(user);db.flush()
                db.add(models.Student(user_id=user.id,programme_id=programme.id,enrollment_no=f'SYN{number:04d}',semester=1 if number==1 else 2,batch='2026'))
        with socket.socket() as listener:
            listener.bind(('127.0.0.1',0));port=listener.getsockname()[1]
        base=f'http://127.0.0.1:{port}';env['PUBLIC_BASE_URL']=base
        server=subprocess.Popen([sys.executable,'-m','uvicorn','app.main:app','--host','127.0.0.1','--port',str(port),'--no-access-log'],env={**os.environ,**env},stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        output=Path('design/verification');output.mkdir(parents=True,exist_ok=True)
        try:
            for _ in range(60):
                try:
                    if httpx.get(base+'/api/health',timeout=1).status_code==200:break
                except httpx.HTTPError:pass
                if server.poll() is not None:raise RuntimeError('Temporary UI server failed')
                time.sleep(.2)
            else:raise RuntimeError('Temporary UI server did not become ready')
            with sync_playwright() as p:
                executable=chrome
                if not executable and Path('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome').exists():executable='/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'
                browser=p.chromium.launch(headless=True,**({'executable_path':executable} if executable else {}))
                context=browser.new_context(viewport={'width':1440,'height':1000})
                page=context.new_page();errors=[]
                page.on('pageerror',lambda error:errors.append(type(error).__name__))
                def login(role):
                    page.goto(base+'/login');page.locator('[name=role]').select_option(role)
                    page.locator('[name=username]').fill('browser-student01@example.com' if role=='student' else f'browser-{role}@example.com')
                    page.locator('[name=password]').fill(password);page.get_by_role('button',name='Login',exact=True).click();page.wait_for_url('**/portal/'+role)
                def screenshot(name):
                    if name.startswith('student-profile'):page.evaluate('window.scrollTo(0,0)')
                    page.screenshot(path=str(output/('student-management-'+name+'.png')),full_page='profile' not in name)
                def no_overflow():assert page.evaluate('document.documentElement.scrollWidth <= innerWidth+1'),'Viewport horizontal overflow'
                login('admin');page.goto(base+'/portal/admin/students')
                expect(page.locator('#student-directory-status')).to_have_text('31 student records.')
                expect(page.locator('#staff-table tbody tr')).to_have_count(25);screenshot('admin-desktop');no_overflow()
                page.get_by_role('button',name='Next',exact=True).click();expect(page.locator('#staff-table tbody tr')).to_have_count(6)
                page.locator('#student-filter [name=q]').fill('SYN0001');page.get_by_role('button',name='Apply filters',exact=True).click()
                expect(page.locator('#student-directory-status')).to_have_text('1 student record.')
                page.get_by_role('button',name='Open profile',exact=True).click()
                expect(page.locator('#edit-student-profile')).to_be_attached()
                screenshot('admin-profile-desktop')
                page.get_by_text('Edit personal and contact information',exact=True).click()
                form=page.locator('#edit-student-profile');form.locator('[name=phone]').fill('9999999999');form.locator('[name=reason]').fill('Synthetic browser contact correction')
                form.get_by_role('button',name='Save profile correction').click()
                expect(page.locator('#student-save-status')).to_have_text('Saved successfully.')
                page.get_by_text('Document verification',exact=True).last.click()
                form=page.locator('#edit-student-documents');form.locator('[name=status]').select_option('verified');form.locator('[name=reason]').fill('Synthetic document review')
                form.get_by_role('button',name='Save verification',exact=True).click();expect(page.locator('#student-save-status')).to_have_text('Saved successfully.')
                page.get_by_text('Edit personal and contact information',exact=True).click()
                form=page.locator('#edit-student-profile');form.locator('[name=name]').fill('SYNTHETIC <img src=x onerror=window.__nexora_xss=1>');form.locator('[name=reason]').fill('Synthetic XSS rendering verification')
                form.get_by_role('button',name='Save profile correction').click();expect(page.locator('#student-save-status')).to_have_text('Saved successfully.')
                assert page.locator('dialog.student-detail img').count()==0
                assert page.evaluate('window.__nexora_xss') is None
                page.get_by_text('Edit personal and contact information',exact=True).click()
                form=page.locator('#edit-student-profile');form.locator('[name=name]').fill('SYNTHETIC Student 01');form.locator('[name=reason]').fill('Restore synthetic test display name')
                form.get_by_role('button',name='Save profile correction').click();expect(page.locator('#student-save-status')).to_have_text('Saved successfully.')
                page.get_by_role('button',name='Close',exact=True).click()
                with page.expect_download() as download:page.get_by_role('button',name='Export filtered CSV',exact=True).click()
                assert download.value.suggested_filename=='nexora-students.csv'
                # Simulated network failure must not appear as an empty directory.
                page.route('**/api/admin/students?*',lambda route:route.abort())
                page.get_by_role('button',name='Apply filters',exact=True).click()
                expect(page.locator('#staff-table')).to_contain_text('Unable to load students')
                page.unroute('**/api/admin/students?*');page.get_by_role('button',name='Apply filters',exact=True).click()
                expect(page.locator('#student-directory-status')).to_have_text('1 student record.')
                for width,height,label in ((768,1024,'admin-tablet'),(390,844,'admin-mobile')):
                    page.set_viewport_size({'width':width,'height':height});no_overflow();screenshot(label)
                page.get_by_role('button',name='Open profile',exact=True).click();expect(page.locator('#edit-student-profile')).to_be_attached();no_overflow();screenshot('admin-profile-mobile')
                # Native Escape and focus return are essential on a modal profile.
                page.keyboard.press('Escape');expect(page.locator('dialog.student-detail')).not_to_be_visible()
                context.close();context=browser.new_context(viewport={'width':1440,'height':1000});page=context.new_page()
                login('student');page.goto(base+'/portal/student/profile')
                expect(page.locator('#self-contact')).to_be_visible()
                form=page.locator('#self-contact');form.locator('[name=address]').fill('SYNTHETIC address');form.locator('[name=city]').fill('Bharuch');form.locator('[name=state]').fill('Gujarat');form.locator('[name=postal_code]').fill('392001')
                form.get_by_role('button',name='Save contact information',exact=True).click()
                expect(page.locator('#self-contact [role=status]')).to_have_text('Contact information saved.')
                expect(page.locator('progress')).to_have_attribute('value','100');screenshot('student-profile-desktop');no_overflow()
                assert page.locator('#self-contact [name=email]').count()==0
                page.set_viewport_size({'width':390,'height':844});no_overflow();screenshot('student-profile-mobile')
                context.close();context=browser.new_context(viewport={'width':1440,'height':1000});page=context.new_page()
                login('faculty');page.goto(base+'/portal/faculty/students')
                expect(page.locator('#student-directory-status')).to_have_text('1 student record.')
                assert page.locator('#staff-table').get_by_text('browser-student01@example.com',exact=True).count()==0
                page.get_by_role('button',name='Open profile',exact=True).click()
                expect(page.locator('dialog.student-detail')).to_contain_text('SYN0001')
                assert 'SYNTHETIC address' not in page.locator('dialog.student-detail').inner_text()
                screenshot('faculty-profile-desktop');no_overflow()
                page.get_by_role('button',name='Close',exact=True).click();screenshot('faculty-directory-desktop')
                page.set_viewport_size({'width':390,'height':844});no_overflow();screenshot('faculty-directory-mobile')
                assert not errors,'Unexpected browser JavaScript errors'
                browser.close()
            report={'status':'PASS','database':'temporary SQLite only','emails_sent':0,
                'viewports':['1440x1000','768x1024','390x844'],
                'checks':['real role login','admin pagination/search','profile correction','document verification','CSV download','network error state/recovery','modal Escape','student self contact persistence','completion progress','faculty scope/privacy','no page overflow']}
            (output/'student-management-browser.json').write_text(json.dumps(report,indent=2)+'\n')
            print('PASS: browser student directory/profile/self-service/faculty/privacy/responsiveness checks; screenshots saved.')
        finally:
            server.terminate()
            try:server.wait(timeout=10)
            except subprocess.TimeoutExpired:server.kill();server.wait()
            engine.dispose()


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--chrome');args=parser.parse_args()
    run(args.chrome)
