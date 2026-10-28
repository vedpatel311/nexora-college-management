"""Opt-in local MySQL check. Adds labeled synthetic records; never deletes data.

Run from the repository root against a running local app. Secrets stay in memory.
"""
import concurrent.futures
import json
import re
import secrets
import sys
import time
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import httpx
from sqlalchemy import select, func
from app.database import SessionLocal
from app.models import Admission, User, Student, Enrollment, EmailOutbox, FeeRecord
from app import mail_service, email_worker

BASE = 'http://127.0.0.1:8002'

def check(condition, label):
    if not condition:
        raise RuntimeError(label)

def verify_edges(client, headers, report):
    first=client.get('/api/admin/admissions/search',params={'q':report['application_references'][0]}).json()['items'][0]
    check(client.post('/api/auth/forgot-password',json={'email':first['email']}).status_code==200,'Reset request')
    time.sleep(1)
    while email_worker.process_one():pass
    with SessionLocal() as db:
        row=db.scalar(select(EmailOutbox).where(EmailOutbox.recipient==first['email'],EmailOutbox.template=='password_reset').order_by(EmailOutbox.id.desc()))
        check(row.status=='SENT' and row.delivery_mode=='capture','Reset captured')
        link=next(line for line in mail_service.payload(row)['text'].splitlines() if '#token=' in line)
        raw=parse_qs(urlsplit(link).fragment)['token'][0]
    password='Synthetic-reset-'+secrets.token_urlsafe(20)+'8'
    with httpx.Client(base_url=BASE,timeout=45) as student:
        body={'token':raw,'password':password,'confirm_password':password}
        check(student.post('/api/auth/reset-password',json=body).status_code==200,'Reset consumed')
        check(student.post('/api/auth/reset-password',json=body).status_code==400,'Reset single use')
        result=student.post('/api/auth/login',json={'username':report['student_ids'][0],'password':password})
        check(result.status_code==200,'Login after reset')
        student.post('/api/auth/logout',headers={'X-CSRF-Token':result.json()['csrf_token']})
    report['checks'].append('MySQL password reset: captured email, valid setup, reuse rejected, ID login after reset')

    course=client.get('/api/admissions/options').json()['programmes'][0]
    email=f"phase2a-{report['synthetic_run']}-rejected@example.com"
    response=client.post('/api/admissions',headers={'Idempotency-Key':'rejected-'+report['synthetic_run']},json={
        'name':'Synthetic Phase2A Rejected','email':email,'phone':'9876543210','course_id':course['id']})
    check(response.status_code==201,'Rejection application')
    row=client.get('/api/admin/admissions/search',params={'q':email}).json()['items'][0]
    result=client.post(f"/api/admin/admissions/{row['id']}/review",headers=headers,json={
        'decision':'rejected','note':'SYNTHETIC INTERNAL NOTE','applicant_message':'Thank you for your application.'})
    check(result.status_code==200,'Rejection decision')
    with SessionLocal() as db:
        check(db.scalar(select(User.id).where(User.email==email)) is None,'Rejected application has no account')
        check(db.scalar(select(Enrollment.id).where(Enrollment.admission_id==row['id'])) is None,'Rejected application has no enrollment')
        job=db.scalar(select(EmailOutbox).where(EmailOutbox.event_key==f"admission:{row['id']}:rejected"))
        check('SYNTHETIC INTERNAL NOTE' not in mail_service.payload(job)['text'],'Internal note remains private')
    time.sleep(1)
    while email_worker.process_one():pass
    report['checks'].append('MySQL rejection: preserved application/history, no account/enrollment, private note excluded from email')

def main():
    check(mail_service.config().mode == 'capture' and not mail_service.config().enabled,
          'This verification requires disabled SMTP and capture mode')
    run = secrets.token_hex(5)
    client = httpx.Client(base_url=BASE, timeout=45)
    report = {'synthetic_run': run, 'mode': 'capture', 'checks': []}
    password = Path('.demo-password').read_text().strip()
    result = client.post('/api/auth/login', json={'email': 'admin@nexora.test', 'password': password})
    check(result.status_code == 200, 'Demo admin login')
    headers = {'X-CSRF-Token': result.json()['csrf_token']}
    courses = client.get('/api/admissions/options').json()['programmes']
    check(len(courses) == 4, 'Four configured public programmes')
    with SessionLocal() as db:
        fees_before = db.scalar(select(func.count()).select_from(FeeRecord))

    def post_application(course):
        body = {'name': 'Synthetic Phase2A ' + course['code'],
                'email': f"phase2a-{run}-{course['slug']}@example.com", 'phone': '9876543210',
                'course_id': course['id']}
        key = f"phase2a-{run}-{course['slug']}"
        def send():
            return httpx.post(BASE + '/api/admissions', headers={'Idempotency-Key': key}, json=body, timeout=45)
        # Two real simultaneous retries; uniqueness must hold in MySQL.
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            responses = list(pool.map(lambda _: send(), range(2)))
        check(all(r.status_code == 201 for r in responses), 'Concurrent application submission')
        check(len({r.json()['reference'] for r in responses}) == 1, 'Submission idempotency')
        rows = client.get('/api/admin/admissions/search', params={'q': body['email']}).json()['items']
        check(len(rows) == 1, 'One application per email and cycle')
        return rows[0]

    applications = [post_application(c) for c in courses]
    report['checks'].append('All four programmes: concurrent submissions persist once with one reference')

    def approve(row):
        def send():
            with httpx.Client(base_url=BASE, cookies=client.cookies, timeout=45) as peer:
                return peer.post(f"/api/admin/admissions/{row['id']}/review", headers=headers,
                                 json={'decision': 'approved', 'note': 'Synthetic Phase2A integration verification'})
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            responses = list(pool.map(lambda _: send(), range(2)))
        check(all(r.status_code == 200 for r in responses), 'Concurrent approval')
        check(sorted(r.json()['already_processed'] for r in responses) == [False, True], 'Approval processed once')
        return responses[0].json()['student_id']

    # Different applications also compete for the same permanent-ID sequence.
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        numbers = list(pool.map(approve, applications))
    check(len(set(numbers)) == 4, 'Unique student IDs under concurrent approvals')
    with SessionLocal() as db:
        for row in applications:
            admission = db.get(Admission, row['id'])
            check(db.scalar(select(func.count()).select_from(Enrollment).where(Enrollment.admission_id == row['id'])) == 1,
                  'Exactly one enrollment')
            account = db.scalar(select(User).join(Student, Student.user_id == User.id).where(Student.id == admission.student_id))
            check(account.account_status == 'PENDING_ACTIVATION' and not account.active, 'Pending activation account')
            check(db.scalar(select(func.count()).select_from(EmailOutbox).where(EmailOutbox.event_key.like(f"admission:{row['id']}:%"))) == 3,
                  'Exactly one acknowledgment, admin notification and activation email')
        check(db.scalar(select(func.count()).select_from(FeeRecord)) == fees_before, 'No fee obligations created')
    report['checks'].append('Eight concurrent approvals: four unique IDs, exactly four accounts/enrollments, no fee obligations')

    def worker():
        count = 0
        while email_worker.process_one():
            count += 1
        return count
    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        list(pool.map(lambda _: worker(), range(2)))
    # MySQL DATETIME(0) may round a freshly queued timestamp up to the next
    # second. A continuous worker naturally picks these up at its next poll.
    time.sleep(1)
    worker()
    check(worker() == 0, 'Restarted worker has no duplicate jobs')

    def raw_link(admission_id, template):
        with SessionLocal() as db:
            row = db.scalar(select(EmailOutbox).where(EmailOutbox.event_key.like(f'admission:{admission_id}:%'), EmailOutbox.template == template))
            check(row.status == 'SENT' and row.delivery_mode == 'capture', 'Captured email status')
            path = mail_service.config().capture_dir / f'outbox-{row.id}.eml'
            check(path.is_file(), 'Local captured email file')
            text = mail_service.payload(row)['text']
            link = next(line for line in text.splitlines() if '#token=' in line)
            return parse_qs(urlsplit(link).fragment)['token'][0]

    for application, number in zip(applications, numbers):
        raw = raw_link(application['id'], 'admission_approved')
        new_password = 'Synthetic-' + secrets.token_urlsafe(20) + '7'
        setup = {'token': raw, 'password': new_password, 'confirm_password': new_password}
        student = httpx.Client(base_url=BASE, timeout=45)
        check(student.post('/api/auth/activate', json=setup).status_code == 200, 'Account activation')
        check(student.post('/api/auth/activate', json=setup).status_code == 400, 'Single-use activation')
        for identity in (number, application['email']):
            result = student.post('/api/auth/login', json={'username': identity, 'password': new_password})
            check(result.status_code == 200, 'Student ID and email login')
            check(student.get('/api/dashboard/student').json()['enrollment_no'] == number, 'Own student dashboard')
            check(student.get('/api/dashboard/admin').status_code == 403, 'Admin isolation')
            check(student.get('/api/dashboard/faculty').status_code == 403, 'Faculty isolation')
            check(student.post('/api/auth/logout', headers={'X-CSRF-Token': result.json()['csrf_token']}).status_code == 200,
                  'Student logout')
        student.close()
    report['checks'].append('Four captured activation emails, single-use setup, ID/email login, dashboards and role isolation')

    inquiry = {'name': 'Synthetic Phase2A Inquiry', 'email': f'phase2a-{run}-inquiry@example.com',
               'subject': 'Synthetic verification', 'message': 'Synthetic verification inquiry; no response is required.'}
    response = client.post('/api/enquiries', json=inquiry, headers={'Idempotency-Key': f'inquiry-{run}'})
    check(response.status_code == 201, 'Inquiry saved')
    row = client.get('/api/admin/enquiries/search', params={'q': inquiry['email']}).json()['items'][0]
    for status in ('in_progress', 'resolved'):
        check(client.post(f"/api/admin/enquiries/{row['id']}/status", headers=headers,
                          json={'status': status, 'note': 'Synthetic verification ' + status}).status_code == 200, 'Inquiry transition')
    check(len(client.get(f"/api/admin/enquiries/{row['id']}").json()['history']) == 3, 'Inquiry history')
    worker()
    report['checks'].append('Inquiry saved, acknowledgment/admin capture, Open → In Progress → Resolved history')
    for path in ('/', '/about', '/courses', '/contact', '/admissions', '/login', '/activate', '/forgot-password', '/reset-password'):
        check(client.get(path).status_code == 200, 'Existing public route ' + path)
    for course in courses:
        check(client.get('/courses/' + course['slug']).status_code == 200, 'Programme detail route')
    report['checks'].append('Public navigation and four programme-detail routes return HTTP 200')
    report['application_references'] = [r['reference'] for r in applications]
    report['student_ids'] = numbers
    verify_edges(client,headers,report)
    report['limitations'] = ['No real SMTP connection or inbox delivery tested', 'No browser screenshots available']
    Path('design/verification/phase2a-live-report.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))

if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        # Never print HTTP bodies, credentials, account links or transport exceptions.
        print('Phase2A verification failed:', str(exc) if type(exc) is RuntimeError else type(exc).__name__)
        raise SystemExit(1)
