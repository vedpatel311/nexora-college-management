"""Opt-in live local MySQL verification. Adds labelled synthetic records; never deletes data.
Run: python -m scripts.verify_student_workflow
Uses the ignored .demo-password; never prints any password.
"""
import json
import secrets
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import httpx
from sqlalchemy import select
from app.database import SessionLocal
from app.models import Programme, Subject, User, FacultyAssignment
from app.main import passwords

base='http://127.0.0.1:8002'

def main():
    suffix=secrets.token_hex(4)
    email=f'synthetic-{suffix}@example.com'
    password=secrets.token_urlsafe(24)
    demo_password=Path('.demo-password').read_text().strip()
    with SessionLocal() as db:
        faculty=User(name='SYNTHETIC Faculty Verification',email=f'synthetic-faculty-{suffix}@example.com',role='faculty',password_hash=passwords.hash(password))
        db.add(faculty);db.flush()
        programme=Programme(code='SYN'+suffix,name='SYNTHETIC verification only '+suffix,semesters=2)
        db.add(programme);db.flush()
        subject=Subject(programme_id=programme.id,code='SYN'+suffix,name='SYNTHETIC Computing '+suffix,semester=1)
        db.add(subject);db.flush()
        db.add(FacultyAssignment(faculty_id=faculty.id,subject_id=subject.id))
        db.commit()
        programme_id,subject_id,faculty_id=programme.id,subject.id,faculty.id
    def expect(response,status=200):
        if response.status_code != status: raise RuntimeError(f'HTTP check failed: expected {status}, got {response.status_code}')
        return response.json() if response.headers.get('content-type','').startswith('application/json') else response
    with httpx.Client(base_url=base) as c:
        expect(c.get('/api/health'))
        expect(c.post('/api/admissions',json={'name':'SYNTHETIC Student Verification','email':email,'phone':'9999999999','programme_id':programme_id}),201)
        def login(role):
            result=expect(c.post('/api/auth/login',json={'email':f'synthetic-faculty-{suffix}@example.com' if role=='faculty' else f'{role}@nexora.test','password':password if role=='faculty' else demo_password}))
            return {'X-CSRF-Token':result['csrf_token']}
        h=login('admin')
        application=next(a for a in expect(c.get('/api/admin/admissions')) if a['email']==email)
        application_url=f"/api/admin/admissions/{application['id']}"
        expect(c.post(application_url+'/review',headers=h,json={'decision':'approved','note':'SYNTHETIC local workflow verification only'}))
        student=expect(c.post(application_url+'/enroll',headers=h,json={'enrollment_no':'SYN'+suffix,'password':password}),201)['student_id']
        day=str(datetime.now(ZoneInfo('Asia/Kolkata')).date())
        lecture=expect(c.post('/api/admin/lectures',headers=h,json={'subject_id':subject_id,'faculty_id':faculty_id,'lecture_date':day,'start_time':'06:00','end_time':'07:00','room':'SYN'+suffix}),201)['id']
        fee=expect(c.post('/api/admin/fees',headers=h,json={'student_id':student,'description':'SYNTHETIC test charge - not a real fee','due_date':day,'amount':'100.00'}),201)['id']
        assessment=expect(c.post('/api/admin/assessments',headers=h,json={'subject_id':subject_id,'title':'SYNTHETIC test assessment','maximum':'50','pass_mark':'20'}),201)['id']
        exam=expect(c.post('/api/admin/exams',headers=h,json={'subject_id':subject_id,'title':'SYNTHETIC published exam','exam_date':day,'start_time':'08:00','end_time':'09:00','room':'SYN'+suffix,'published':True}),201)['id']
        ticket=expect(c.post('/api/admin/hall-tickets',headers=h,json={'student_id':student,'examination_id':exam}),201)['id']
        expect(c.post('/api/admin/notices',headers=h,json={'title':'SYNTHETIC targeted notice','body':'Local verification only. Not a real college notice.','audience':'student','programme_id':programme_id,'semester':1}),201)
        h=login('faculty')
        expect(c.get(f'/api/faculty/subjects/{subject_id}/roster'))
        expect(c.post(f'/api/faculty/lectures/{lecture}/attendance',headers=h,json={'entries':[{'student_id':student,'present':True}]}))
        mark=expect(c.post(f'/api/faculty/assessments/{assessment}/marks',headers=h,json={'student_id':student,'score':'40'}))['id']
        expect(c.post(f'/api/faculty/marks/{mark}/submit',headers=h))
        h=login('admin')
        expect(c.post(f'/api/admin/marks/{mark}/publish',headers=h))
        expect(c.post(f'/api/admin/fees/{fee}/verify',headers=h,json={'note':'SYNTHETIC admin confirmation - no money transferred'}))
        auth=expect(c.post('/api/auth/login',json={'email':email,'password':password}))
        overview=expect(c.get('/api/student/overview'))
        assert overview['attendance'][0]['percentage']==100
        assert overview['fees'][0]['status']=='Paid (verified)'
        assert overview['results'][0]['score']=='40.00'
        pdf=expect(c.get(f'/api/student/results/{mark}/pdf'))
        assert pdf.content.startswith(b'%PDF-')
        Path('design/verification/synthetic-assessment-result.pdf').write_bytes(pdf.content)
        ticket_pdf=expect(c.get(f'/api/student/hall-tickets/{ticket}/pdf'))
        assert ticket_pdf.content.startswith(b'%PDF-')
        Path('design/verification/synthetic-hall-ticket.pdf').write_bytes(ticket_pdf.content)
        assistant=expect(c.post('/api/assistant',headers={'X-CSRF-Token':auth['csrf_token']},json={'message':'my attendance'}))
        assert '100.0%' in assistant['answer']
        for page in ('profile','subjects','timetable','attendance','fees','exams','results','notices','downloads'):
            expect(c.get('/api/student/'+page))
            expect(c.get('/portal/student/'+page))
        expect(c.get('/api/dashboard/admin'),403)
        expect(c.post('/api/auth/logout',headers={'X-CSRF-Token':auth['csrf_token']}))
        expect(c.get('/api/student/overview'),401)
        for role in ('admin','faculty','student'):
            h=login(role)
            expect(c.get('/api/dashboard/'+role))
            expect(c.post('/api/auth/logout',headers=h))
    report={'status':'PASS','database':'MySQL','synthetic_programme_code':'SYN'+suffix,'checks':['admission','approval','enrollment','faculty roster','attendance entry','student attendance','marks submission','admin publication','student result','protected PDF','authorized hall ticket PDF','authenticated assistant','admin fee verification','student pages','notices','exam schedule','role authorization','three role login/logout'],'browser_screenshots':'unavailable - no browser connection/computer-use access','data_policy':'Synthetic audit records retained; no resets or deletions.'}
    Path('design/verification/student-live-report.json').write_text(json.dumps(report,indent=2)+'\n')
    print('PASS: live MySQL student academic workflow, PDF download, navigation APIs, ownership and three role login/logout. Synthetic records retained.')
if __name__=='__main__':main()
