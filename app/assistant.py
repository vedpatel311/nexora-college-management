"""Small deterministic assistant: public configured FAQs and authorized read-only facts."""
from fastapi import APIRouter, Depends, Request, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select, func
from sqlalchemy.orm import Session
from .database import get_db
from .models import PublicCourse, SiteSetting, Student, FacultyAssignment, Subject
from .main import current_auth
from .academics import own_student, attendance_summary, fees, results

router=APIRouter(prefix='/api')
class Question(BaseModel):
    message:str=Field(min_length=1,max_length=500)
@router.post('/assistant')
def ask(body:Question,request:Request,db:Session=Depends(get_db)):
    question=body.message.lower().strip()
    if any(word in question for word in ('my attendance','my marks','my result','my fees','my subjects')):
        user,_=current_auth(request,db)
        if user.role=='student':
            student=own_student(db,user)
            if 'attendance' in question:
                data=attendance_summary(db,student)
                answer='; '.join(f"{r['code']}: {r['present']}/{r['total']} ({r['percentage']}%)" for r in data) or 'No attendance has been recorded for you.'
            elif 'fees' in question:
                data=fees(db,student)
                answer='; '.join(f"{r['details']}: {r['currency']} {r['amount']}, {r['status']}" for r in data) or 'No fee records have been issued to you.'
            elif 'subject' in question:
                data=db.scalars(select(Subject).where(Subject.programme_id==student.programme_id,Subject.semester==student.semester)).all() if student else []
                answer='; '.join(f'{s.code}: {s.name}' for s in data) or 'No subjects are listed for your class.'
            else:
                data=results(db,student)
                answer='; '.join(f"{r['code']} / {r['assessment']}: {r['score']}/{r['maximum']} ({r['outcome']})" for r in data) or 'No results have been published for you.'
            return {'answer':answer,'link':'/portal/student'}
        if user.role=='faculty' and 'subject' in question:
            names=db.scalars(select(Subject.name).join(FacultyAssignment,FacultyAssignment.subject_id==Subject.id).where(FacultyAssignment.faculty_id==user.id)).all()
            return {'answer':'; '.join(names) or 'No subjects are assigned to you.','link':'/portal/faculty/subjects'}
        raise HTTPException(403,'This academic enquiry is available only for your own student records or assigned faculty subjects.')
    courses=db.scalars(select(PublicCourse).order_by(PublicCourse.id)).all()
    if 'duration' in question:
        course=next((c for c in courses if c.code.lower() in question or c.slug in question),None)
        if course:
            from .models import Programme
            programme=db.get(Programme,course.programme_id) if course.programme_id else None
            value=course.duration or (f'{programme.semesters} semesters' if programme else 'not yet confirmed; contact admissions')
            return {'answer':f'{course.code} duration: {value}.','link':'/courses/'+course.slug}
    if any(word in question for word in ('course','programme','bca','mca','b.sc','m.sc')):
        return {'answer':'Nexora lists '+', '.join(c.code+' — '+c.name for c in courses)+'. Confirm eligibility, fees and current admissions availability before applying.','link':'/courses'}
    if any(word in question for word in ('admission','apply','application')):
        return {'answer':'Open Admissions, enter your full name, email and phone, select an available course and submit. Keep your reference. An administrator reviews the application before approval and enrollment.','link':'/admissions'}
    if any(word in question for word in ('login','log in','portal','password','sign in')):
        return {'answer':'Open Portal Login, select your role and enter your college-issued email and password. Ask your administrator for account access. Never share your password in this chat.','link':'/login'}
    if any(word in question for word in ('contact','phone','address','email','office')):
        settings={s.key:s.value for s in db.scalars(select(SiteSetting))}
        text='; '.join(k.replace('_',' ')+': '+v for k,v in settings.items() if v)
        return {'answer':text or 'Verified college contact details have not been published. You can submit a message on Contact.','link':'/contact'}
    return {'answer':'I can help with courses, admissions, contact details and portal login. Signed-in students can ask about their own attendance, fees, subjects and published results.','link':'/courses'}
