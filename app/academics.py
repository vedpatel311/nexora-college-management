"""Role-checked academic APIs. Student queries never accept a student identity."""
from datetime import date, time, datetime
from decimal import Decimal
from typing import Literal
from zoneinfo import ZoneInfo
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator, field_validator
from sqlalchemy import select, func, or_, and_, Integer
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from .database import get_db
from .main import require_role
from .models import (User, Programme, Subject, Student, FacultyAssignment, Lecture,
                     Attendance, FeeRecord, Examination, Assessment, Mark, Notice, utcnow)

router = APIRouter(prefix='/api')
student_role, faculty_role, admin_role = (require_role(r) for r in ('student','faculty','admin'))

def today():
    return datetime.now(ZoneInfo('Asia/Kolkata')).date()

def commit(db):
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, 'Duplicate or conflicting record')

def get_or_404(db, model, key):
    row = db.get(model, key)
    if row is None:
        raise HTTPException(404, 'Record not found')
    return row

def own_student(db, user):
    return db.scalar(select(Student).where(Student.user_id == user.id))

def subject_scope(student):
    return and_(Subject.programme_id == student.programme_id, Subject.semester == student.semester)

def assigned(db, user, subject_id):
    subject = get_or_404(db, Subject, subject_id)
    if user.role == 'faculty' and not db.scalar(select(FacultyAssignment.id).where(FacultyAssignment.faculty_id == user.id, FacultyAssignment.subject_id == subject_id)):
        raise HTTPException(403, 'Subject is not assigned to you')
    return subject

def roster_check(db, subject, student_id):
    student = get_or_404(db, Student, student_id)
    if student.programme_id != subject.programme_id or student.semester != subject.semester:
        raise HTTPException(403, 'Student is outside this class roster')
    return student

def timetable(db, student):
    if not student:
        return []
    rows = db.execute(select(Lecture, Subject, User.name).join(Subject, Lecture.subject_id == Subject.id).join(User, Lecture.faculty_id == User.id).where(subject_scope(student)).order_by(Lecture.lecture_date, Lecture.start_time)).all()
    attendance = dict(db.execute(select(Attendance.lecture_id, Attendance.present).where(Attendance.student_id == student.id)).all())
    return [{'id':l.id,'date':l.lecture_date,'start':l.start_time,'end':l.end_time,'faculty':faculty,'course':s.name,'code':s.code,'room':l.room,'class_type':l.class_type,'attendance':('Present' if attendance[l.id] else 'Absent') if l.id in attendance else 'Not recorded'} for l,s,faculty in rows]

def attendance_summary(db, student):
    if not student:
        return []
    rows = db.execute(select(Subject.code, Subject.name, Lecture.class_type, func.count(Attendance.id), func.sum(Attendance.present.cast(Integer))).select_from(Attendance).join(Lecture, Attendance.lecture_id == Lecture.id).join(Subject, Lecture.subject_id == Subject.id).where(Attendance.student_id == student.id).group_by(Subject.id, Subject.code, Subject.name, Lecture.class_type)).all()
    return [{'code':code,'course':name,'class_type':kind,'present':int(present or 0),'total':total,'percentage':round(int(present or 0)*100/total,1)} for code,name,kind,total,present in rows]

def fees(db, student):
    if not student:
        return []
    return [{'id':r.id,'date':r.due_date,'details':r.description,'amount':str(r.amount),'currency':r.currency,'status':'Paid (verified)' if r.verified_at else 'Due','verified_at':r.verified_at} for r in db.scalars(select(FeeRecord).where(FeeRecord.student_id == student.id).order_by(FeeRecord.due_date))]

def results(db, student):
    if not student:
        return []
    rows = db.execute(select(Mark, Assessment, Subject).join(Assessment, Mark.assessment_id == Assessment.id).join(Subject, Assessment.subject_id == Subject.id).where(Mark.student_id == student.id, Mark.status == 'published', Mark.published_at.is_not(None)).order_by(Subject.semester, Subject.code)).all()
    return [{'id':m.id,'semester':s.semester,'code':s.code,'course':s.name,'assessment':a.title,'score':str(m.score),'maximum':str(a.maximum),'outcome':'Pass' if m.score >= a.pass_mark else 'Fail','published_at':m.published_at} for m,a,s in rows]

def exams(db, student):
    if not student:
        return []
    return [{'id':e.id,'title':e.title,'course':s.name,'code':s.code,'date':e.exam_date,'start':e.start_time,'end':e.end_time,'room':e.room} for e,s in db.execute(select(Examination, Subject).join(Subject, Examination.subject_id == Subject.id).where(subject_scope(student), Examination.published == True).order_by(Examination.exam_date, Examination.start_time))]

@router.get('/student/overview')
def student_overview(user=Depends(student_role), db: Session=Depends(get_db)):
    student = own_student(db,user)
    return {'timetable':timetable(db,student), 'attendance':attendance_summary(db,student), 'fees':fees(db,student), 'results':results(db,student), 'today':today()}

@router.get('/student/profile')
def profile(user=Depends(student_role), db: Session=Depends(get_db)):
    student = own_student(db,user)
    programme = db.get(Programme, student.programme_id) if student else None
    return {'name':user.name,'email':user.email,'enrollment_no':student.enrollment_no if student else None,'semester':student.semester if student else None,'programme':programme.name if programme else None}

@router.get('/student/{section}')
def student_section(section: str, user=Depends(student_role), db: Session=Depends(get_db)):
    student = own_student(db,user)
    readers = {'timetable':timetable, 'attendance':attendance_summary, 'fees':fees, 'results':results, 'exams':exams}
    if section in readers:
        return readers[section](db,student)
    if section == 'subjects':
        return [{'code':s.code,'name':s.name,'semester':s.semester} for s in db.scalars(select(Subject).where(subject_scope(student)))] if student else []
    if section == 'notices':
        query = select(Notice).where(Notice.audience.in_(['all','student']))
        query = query.where(or_(Notice.programme_id.is_(None), Notice.programme_id == student.programme_id),or_(Notice.semester.is_(None),Notice.semester == student.semester)) if student else query.where(Notice.programme_id.is_(None),Notice.semester.is_(None))
        return [{'title':n.title,'body':n.body,'published_at':n.published_at} for n in db.scalars(query.order_by(Notice.published_at.desc()))]
    if section == 'downloads':
        documents=[{'title':f"Published result — {r['code']} / {r['assessment']}",'url':f"/api/student/results/{r['id']}/pdf"} for r in results(db,student)]
        if student:
            for ticket,exam in db.execute(select(HallTicket,Examination).join(Examination,HallTicket.examination_id==Examination.id).where(HallTicket.student_id==student.id,Examination.published==True)):
                documents.append({'title':'Hall Ticket — '+exam.title,'url':f'/api/student/hall-tickets/{ticket.id}/pdf'})
        return documents
    raise HTTPException(404, 'Student section not found')

class CleanBody(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

class LectureBody(CleanBody):
    subject_id: int = Field(gt=0)
    faculty_id: int = Field(gt=0)
    lecture_date: date
    start_time: time
    end_time: time
    room: str = Field(min_length=1,max_length=60)
    class_type: Literal['Theory','Practical'] = 'Theory'
    @model_validator(mode='after')
    def times(self):
        if self.end_time <= self.start_time:
            raise ValueError('End time must be after start time')
        return self

@router.post('/admin/lectures',status_code=201)
def create_lecture(body: LectureBody, user=Depends(admin_role), db: Session=Depends(get_db)):
    get_or_404(db,Subject,body.subject_id)
    faculty = get_or_404(db,User,body.faculty_id)
    if faculty.role != 'faculty' or not faculty.active or not db.scalar(select(FacultyAssignment.id).where(FacultyAssignment.faculty_id == faculty.id, FacultyAssignment.subject_id == body.subject_id)):
        raise HTTPException(422,'Choose faculty assigned to this subject')
    conflict = db.scalar(select(Lecture.id).where(Lecture.lecture_date == body.lecture_date,Lecture.start_time < body.end_time,Lecture.end_time > body.start_time,or_(Lecture.faculty_id == body.faculty_id,Lecture.room == body.room)))
    if conflict:
        raise HTTPException(409,'Faculty or room is already scheduled at this time')
    row = Lecture(**body.model_dump(),created_by=user.id)
    db.add(row); commit(db)
    return {'id':row.id}

@router.get('/faculty/lectures')
def faculty_lectures(user=Depends(faculty_role), db: Session=Depends(get_db)):
    return [{'id':l.id,'date':l.lecture_date,'start':l.start_time,'end':l.end_time,'room':l.room,'subject_id':s.id,'course':s.name} for l,s in db.execute(select(Lecture,Subject).join(Subject,Lecture.subject_id == Subject.id).join(FacultyAssignment,and_(FacultyAssignment.subject_id == Subject.id,FacultyAssignment.faculty_id == user.id)).where(Lecture.faculty_id == user.id).order_by(Lecture.lecture_date,Lecture.start_time))]

@router.get('/faculty/subjects/{subject_id}/roster')
def roster(subject_id:int, user=Depends(faculty_role), db: Session=Depends(get_db)):
    subject = assigned(db,user,subject_id)
    return [{'id':s.id,'name':name,'enrollment_no':s.enrollment_no} for s,name in db.execute(select(Student,User.name).join(User,Student.user_id == User.id).where(Student.programme_id == subject.programme_id,Student.semester == subject.semester))]

class AttendanceEntry(BaseModel):
    student_id: int = Field(gt=0)
    present: bool
class AttendanceBody(BaseModel):
    entries: list[AttendanceEntry] = Field(min_length=1,max_length=300)

@router.post('/faculty/lectures/{lecture_id}/attendance')
def mark_attendance(lecture_id:int, body:AttendanceBody, user=Depends(faculty_role), db: Session=Depends(get_db)):
    lecture = db.scalar(select(Lecture).where(Lecture.id == lecture_id).with_for_update())
    if not lecture:
        raise HTTPException(404,'Lecture not found')
    subject = assigned(db,user,lecture.subject_id)
    if lecture.faculty_id != user.id:
        raise HTTPException(403,'Lecture belongs to another faculty member')
    if lecture.lecture_date > today():
        raise HTTPException(422,'Future attendance cannot be recorded')
    if len({e.student_id for e in body.entries}) != len(body.entries):
        raise HTTPException(422,'Duplicate student in attendance submission')
    for entry in body.entries:
        roster_check(db,subject,entry.student_id)
    existing = {r.student_id:r for r in db.scalars(select(Attendance).where(Attendance.lecture_id == lecture_id))}
    for entry in body.entries:
        row = existing.get(entry.student_id)
        if row:
            # Corrections require an explicit audited correction workflow, not silent overwrite.
            if row.present != entry.present:
                raise HTTPException(409,'Attendance already recorded; correction requires administrative review')
        else:
            db.add(Attendance(lecture_id=lecture_id,student_id=entry.student_id,present=entry.present,marked_by=user.id))
    commit(db)
    return {'recorded':len(body.entries)}

class FeeBody(CleanBody):
    student_id:int = Field(gt=0)
    description:str = Field(min_length=1,max_length=200)
    due_date:date
    amount:Decimal = Field(ge=0,max_digits=12,decimal_places=2)
    currency:Literal['INR'] = 'INR'
@router.post('/admin/fees',status_code=201)
def create_fee(body:FeeBody,user=Depends(admin_role),db:Session=Depends(get_db)):
    get_or_404(db,Student,body.student_id)
    row=FeeRecord(**body.model_dump(),created_by=user.id)
    db.add(row);commit(db)
    return {'id':row.id}
class VerificationBody(CleanBody):
    note:str = Field(min_length=10,max_length=500)
@router.post('/admin/fees/{fee_id}/verify')
def verify_fee(fee_id:int,body:VerificationBody,user=Depends(admin_role),db:Session=Depends(get_db)):
    row=db.scalar(select(FeeRecord).where(FeeRecord.id == fee_id).with_for_update())
    if not row: raise HTTPException(404,'Fee record not found')
    if row.verified_at: raise HTTPException(409,'Payment already verified')
    row.verified_by,row.verified_at,row.verification_note=user.id,utcnow(),body.note
    commit(db)
    return {'status':'Paid (verified)'}

class AssessmentBody(CleanBody):
    subject_id:int = Field(gt=0)
    title:str = Field(min_length=1,max_length=160)
    maximum:Decimal = Field(gt=0,max_digits=8,decimal_places=2)
    pass_mark:Decimal = Field(ge=0,max_digits=8,decimal_places=2)
    @model_validator(mode='after')
    def limits(self):
        if self.pass_mark > self.maximum: raise ValueError('Pass mark exceeds maximum')
        return self
@router.post('/admin/assessments',status_code=201)
def create_assessment(body:AssessmentBody,user=Depends(admin_role),db:Session=Depends(get_db)):
    get_or_404(db,Subject,body.subject_id)
    row=Assessment(**body.model_dump(),created_by=user.id)
    db.add(row);commit(db)
    return {'id':row.id}

@router.get('/faculty/assessments')
def faculty_assessments(user=Depends(faculty_role),db:Session=Depends(get_db)):
    return [{'id':a.id,'subject_id':a.subject_id,'title':a.title,'course':s.name,'maximum':str(a.maximum),'pass_mark':str(a.pass_mark)} for a,s in db.execute(select(Assessment,Subject).join(Subject,Assessment.subject_id == Subject.id).join(FacultyAssignment,FacultyAssignment.subject_id == Subject.id).where(FacultyAssignment.faculty_id == user.id))]
class MarksBody(BaseModel):
    student_id:int = Field(gt=0)
    score:Decimal = Field(ge=0,max_digits=8,decimal_places=2)
@router.post('/faculty/assessments/{assessment_id}/marks')
def enter_mark(assessment_id:int,body:MarksBody,user=Depends(faculty_role),db:Session=Depends(get_db)):
    assessment=get_or_404(db,Assessment,assessment_id)
    subject=assigned(db,user,assessment.subject_id)
    roster_check(db,subject,body.student_id)
    if body.score > assessment.maximum: raise HTTPException(422,'Score exceeds assessment maximum')
    row=db.scalar(select(Mark).where(Mark.assessment_id == assessment_id,Mark.student_id == body.student_id).with_for_update())
    if row and row.status != 'draft': raise HTTPException(409,'Submitted or published marks cannot be edited')
    if row: row.score,row.entered_by=body.score,user.id
    else:
        row=Mark(assessment_id=assessment_id,student_id=body.student_id,score=body.score,entered_by=user.id)
        db.add(row)
    commit(db)
    return {'id':row.id,'status':row.status}
@router.post('/faculty/marks/{mark_id}/submit')
def submit_mark(mark_id:int,user=Depends(faculty_role),db:Session=Depends(get_db)):
    row=db.scalar(select(Mark).where(Mark.id == mark_id).with_for_update())
    if not row: raise HTTPException(404,'Mark not found')
    assigned(db,user,get_or_404(db,Assessment,row.assessment_id).subject_id)
    if row.entered_by != user.id: raise HTTPException(403,'Only the entering faculty may submit these marks')
    if row.status != 'draft': raise HTTPException(409,'Marks already submitted')
    row.status,row.submitted_at='submitted',utcnow();commit(db)
    return {'status':row.status}
@router.post('/admin/marks/{mark_id}/publish')
def publish_mark(mark_id:int,user=Depends(admin_role),db:Session=Depends(get_db)):
    row=db.scalar(select(Mark).where(Mark.id == mark_id).with_for_update())
    if not row: raise HTTPException(404,'Mark not found')
    if row.status != 'submitted': raise HTTPException(409,'Only submitted marks can be published')
    row.status,row.published_by,row.published_at='published',user.id,utcnow();commit(db)
    return {'status':row.status}

@router.get('/student/results/{mark_id}/pdf')
def result_pdf(mark_id:int,user=Depends(student_role),db:Session=Depends(get_db)):
    from io import BytesIO
    from xml.sax.saxutils import escape
    from fastapi import Response
    from reportlab.lib import colors
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
    student=own_student(db,user)
    result=next((r for r in results(db,student) if r['id'] == mark_id),None)
    if result is None: raise HTTPException(404,'Published result not found')
    output=BytesIO()
    doc=SimpleDocTemplate(output,title='Nexora published assessment result',author='Nexora CMS',leftMargin=42,rightMargin=42,topMargin=42,bottomMargin=42)
    styles=getSampleStyleSheet()
    p=lambda value:Paragraph(escape(str(value)),styles['BodyText'])
    content=[Paragraph('NEXORA',styles['Title']),Paragraph('Published assessment result',styles['Heading2']),Spacer(1,16),p(user.name),p(f'Enrollment: {student.enrollment_no}'),p(f"Semester: {result['semester']}"),Spacer(1,20)]
    data=[[p('Course'),p(result['code']+' - '+result['course'])],[p('Assessment'),p(result['assessment'])],[p('Marks'),p(result['score']+' / '+result['maximum'])],[p('Outcome'),p(result['outcome'])],[p('Published'),p(result['published_at'].strftime('%d %b %Y'))]]
    table=Table(data,colWidths=[115,380])
    table.setStyle(TableStyle([('BACKGROUND',(0,0),(0,-1),colors.HexColor('#edf2f7')),('GRID',(0,0),(-1,-1),.5,colors.HexColor('#d7e0eb')),('VALIGN',(0,0),(-1,-1),'TOP'),('LEFTPADDING',(0,0),(-1,-1),10),('RIGHTPADDING',(0,0),(-1,-1),10),('TOPPADDING',(0,0),(-1,-1),10),('BOTTOMPADDING',(0,0),(-1,-1),10)]))
    content.extend([table,Spacer(1,18),p('This statement contains a published assessment result. It is not a consolidated semester marksheet. SGPA/CGPA requires institutional credit and grading configuration.')])
    def white_page(canvas, document):
        canvas.saveState()
        canvas.setFillColor(colors.white)
        canvas.rect(0,0,*document.pagesize,fill=1,stroke=0)
        canvas.restoreState()
    doc.build(content,onFirstPage=white_page,onLaterPages=white_page)
    return Response(output.getvalue(),media_type='application/pdf',headers={'Content-Disposition':f'attachment; filename="nexora-result-{mark_id}.pdf"','Cache-Control':'private, no-store'})

class NoticeBody(CleanBody):
    title:str = Field(min_length=1,max_length=160)
    body:str = Field(min_length=1,max_length=6000)
    audience:Literal['all','student','faculty']
    programme_id:int|None = Field(default=None,gt=0)
    semester:int|None = Field(default=None,gt=0)
@router.post('/admin/notices',status_code=201)
def create_notice(body:NoticeBody,user=Depends(admin_role),db:Session=Depends(get_db)):
    if body.semester and not body.programme_id: raise HTTPException(422,'Semester targeting requires a programme')
    if body.programme_id:
        programme=get_or_404(db,Programme,body.programme_id)
        if body.semester and body.semester>programme.semesters: raise HTTPException(422,'Invalid semester')
    row=Notice(**body.model_dump(),published_by=user.id)
    db.add(row);commit(db)
    return {'id':row.id}

class ExamBody(CleanBody):
    title:str = Field(min_length=1,max_length=160)
    subject_id:int = Field(gt=0)
    exam_date:date
    start_time:time
    end_time:time
    room:str = Field(min_length=1,max_length=60)
    published:bool=False
    @model_validator(mode='after')
    def times(self):
        if self.end_time <= self.start_time: raise ValueError('End time must be after start time')
        return self
@router.post('/admin/exams',status_code=201)
def create_exam(body:ExamBody,user=Depends(admin_role),db:Session=Depends(get_db)):
    get_or_404(db,Subject,body.subject_id)
    row=Examination(**body.model_dump(),created_by=user.id)
    db.add(row);commit(db)
    return {'id':row.id}

@router.get('/faculty/subjects')
def faculty_subjects(user=Depends(faculty_role),db:Session=Depends(get_db)):
    return [{'id':s.id,'code':s.code,'name':s.name,'semester':s.semester,'programme':p.name} for s,p in db.execute(select(Subject,Programme).join(Programme,Subject.programme_id == Programme.id).join(FacultyAssignment,FacultyAssignment.subject_id == Subject.id).where(FacultyAssignment.faculty_id == user.id))]

@router.get('/faculty/marks')
def faculty_marks(user=Depends(faculty_role),db:Session=Depends(get_db)):
    return [{'id':m.id,'assessment':a.title,'course':s.name,'student':u.name,'enrollment_no':student.enrollment_no,'score':str(m.score),'maximum':str(a.maximum),'status':m.status} for m,a,s,student,u in db.execute(select(Mark,Assessment,Subject,Student,User).join(Assessment,Mark.assessment_id == Assessment.id).join(Subject,Assessment.subject_id == Subject.id).join(Student,Mark.student_id == Student.id).join(User,Student.user_id == User.id).join(FacultyAssignment,FacultyAssignment.subject_id == Subject.id).where(FacultyAssignment.faculty_id == user.id))]

@router.get('/faculty/notices')
def faculty_notices(user=Depends(faculty_role),db:Session=Depends(get_db)):
    scopes=db.execute(select(Subject.programme_id,Subject.semester).join(FacultyAssignment,FacultyAssignment.subject_id == Subject.id).where(FacultyAssignment.faculty_id == user.id)).all()
    scope_conditions=[and_(Notice.programme_id == p,or_(Notice.semester.is_(None),Notice.semester == s)) for p,s in scopes]
    query=select(Notice).where(Notice.audience.in_(['all','faculty']),or_(and_(Notice.programme_id.is_(None),Notice.semester.is_(None)),*scope_conditions)).order_by(Notice.published_at.desc())
    return [{'title':n.title,'body':n.body,'published_at':n.published_at} for n in db.scalars(query)]

@router.get('/admin/records/{section}')
def admin_records(section:str,user=Depends(admin_role),db:Session=Depends(get_db)):
    if section=='students':
        return [{'id':s.id,'name':u.name,'email':u.email,'enrollment_no':s.enrollment_no,'programme_id':s.programme_id,'semester':s.semester,'active':u.active} for s,u in db.execute(select(Student,User).join(User,Student.user_id == User.id).order_by(Student.id.desc()).limit(500))]
    if section=='faculty':
        return [{'id':u.id,'name':u.name,'email':u.email,'active':u.active} for u in db.scalars(select(User).where(User.role=='faculty').order_by(User.id))]
    if section=='marks':
        return [{'id':m.id,'student_id':m.student_id,'enrollment_no':s.enrollment_no,'assessment_id':a.id,'assessment':a.title,'score':str(m.score),'maximum':str(a.maximum),'status':m.status,'submitted_at':m.submitted_at,'published_at':m.published_at} for m,a,s in db.execute(select(Mark,Assessment,Student).join(Assessment,Mark.assessment_id == Assessment.id).join(Student,Mark.student_id == Student.id).order_by(Mark.id.desc()).limit(500))]
    registry={'programmes':Programme,'subjects':Subject,'assignments':FacultyAssignment,'lectures':Lecture,'attendance':Attendance,'exams':Examination,'assessments':Assessment,'fees':FeeRecord,'notices':Notice,'hall-tickets':HallTicket}
    model=registry.get(section)
    if model is None: raise HTTPException(404,'Section not found')
    return [{c.name:getattr(row,c.name) for c in model.__table__.columns} for row in db.scalars(select(model).order_by(model.id.desc()).limit(500))]

class ProgrammeBody(CleanBody):
    code:str = Field(min_length=2,max_length=20,pattern=r'^[A-Za-z0-9 .-]+$')
    name:str = Field(min_length=3,max_length=160)
    semesters:int = Field(ge=1,le=20)
@router.post('/admin/programmes',status_code=201)
def create_programme(body:ProgrammeBody,user=Depends(admin_role),db:Session=Depends(get_db)):
    row=Programme(code=body.code.upper(),name=body.name,semesters=body.semesters)
    db.add(row);commit(db)
    return {'id':row.id}

class SubjectBody(CleanBody):
    programme_id:int = Field(gt=0)
    code:str = Field(min_length=2,max_length=30)
    name:str = Field(min_length=2,max_length=160)
    semester:int = Field(gt=0)
@router.post('/admin/subjects',status_code=201)
def create_subject(body:SubjectBody,user=Depends(admin_role),db:Session=Depends(get_db)):
    programme=get_or_404(db,Programme,body.programme_id)
    if body.semester>programme.semesters: raise HTTPException(422,'Semester is outside programme range')
    row=Subject(**body.model_dump());db.add(row);commit(db)
    return {'id':row.id}

class AssignmentBody(BaseModel):
    faculty_id:int = Field(gt=0)
    subject_id:int = Field(gt=0)
@router.post('/admin/assignments',status_code=201)
def create_assignment(body:AssignmentBody,user=Depends(admin_role),db:Session=Depends(get_db)):
    faculty=get_or_404(db,User,body.faculty_id)
    get_or_404(db,Subject,body.subject_id)
    if faculty.role!='faculty' or not faculty.active: raise HTTPException(422,'Choose active faculty')
    row=FacultyAssignment(**body.model_dump());db.add(row);commit(db)
    return {'id':row.id}

class FacultyBody(CleanBody):
    name:str = Field(min_length=2,max_length=120)
    email:str = Field(max_length=255)
    password:str = Field(min_length=12,max_length=128)
    @field_validator('email')
    @classmethod
    def valid_email(cls,value):
        from email_validator import validate_email,EmailNotValidError
        try:return validate_email(value,check_deliverability=False,test_environment=True).normalized
        except EmailNotValidError as exc:raise ValueError('Invalid email address') from exc
@router.post('/admin/faculty',status_code=201)
def create_faculty(body:FacultyBody,user=Depends(admin_role),db:Session=Depends(get_db)):
    from .main import passwords
    email=body.email.lower()
    row=User(name=body.name,email=email,role='faculty',password_hash=passwords.hash(body.password))
    db.add(row);commit(db)
    return {'id':row.id}


class CourseConfiguration(CleanBody):
    accepts_applications:bool=True
    tuition_amount_inr:Decimal|None=Field(default=None,ge=0,max_digits=12,decimal_places=2)
    fee_is_indicative:bool=False
    fee_period:str|None=Field(default=None,max_length=80)
    fees_approved:bool=False
    honours_route:str|None=Field(default=None,max_length=200)
    honours_verified:bool=False
    fee_summary:str|None=Field(default=None,max_length=160)
    description:str=Field(min_length=10,max_length=3000)
    duration:str|None=Field(default=None,max_length=80)
    programme_id:int|None=Field(default=None,gt=0)
    introduction:str|None=Field(default=None,max_length=2000)
    degree_level:Literal['Undergraduate','Postgraduate']|None=None
    learning_areas:list[str]|None=Field(default=None,max_length=25)
    curriculum:str|None=Field(default=None,max_length=6000)
    curriculum_verified:bool=False
    practical_opportunities:list[str]|None=Field(default=None,max_length=25)
    career_paths:list[str]|None=Field(default=None,max_length=25)
    eligibility:str|None=Field(default=None,max_length=6000)
    eligibility_verified:bool=False
    image_path:str|None=Field(default=None,max_length=255,pattern=r'^/assets/images/[a-zA-Z0-9_-]+\.webp$')
    image_alt:str|None=Field(default=None,max_length=255)
    @field_validator('learning_areas','practical_opportunities','career_paths')
    @classmethod
    def valid_items(cls,values):
        if values is not None and any(not v.strip() or len(v)>500 for v in values):
            raise ValueError('List entries must contain 1–500 characters')
        return [v.strip() for v in values] if values is not None else None

@router.get('/admin/courses/{course_id}')
def course_configuration(course_id:int,user=Depends(admin_role),db:Session=Depends(get_db)):
    from .models import PublicCourse
    from .course_content import course_data
    return course_data(get_or_404(db,PublicCourse,course_id),admin=True)

@router.post('/admin/courses/{course_id}')
def configure_course(course_id:int,body:CourseConfiguration,user=Depends(admin_role),db:Session=Depends(get_db)):
    from .models import PublicCourse
    from .main import ROOT
    row=get_or_404(db,PublicCourse,course_id)
    if body.programme_id:get_or_404(db,Programme,body.programme_id)
    if body.image_path and not (ROOT/'frontend'/body.image_path.removeprefix('/assets/')).is_file():
        raise HTTPException(422,'Choose an existing local programme image')
    values=body.model_dump(exclude_unset=True)
    fee_changed=any(key in values and values[key]!=getattr(row,key) for key in ('fee_summary','fee_period','tuition_amount_inr','fee_is_indicative'))
    honours_changed='honours_route' in values and values['honours_route']!=row.honours_route
    for key,value in values.items():setattr(row,key,value)
    if fee_changed and 'fees_approved' not in values:row.fees_approved=False
    if honours_changed and 'honours_verified' not in values:row.honours_verified=False
    if row.fees_approved:
        if row.tuition_amount_inr is None and not (row.fee_summary or '').strip():
            raise HTTPException(422,'Provide a Nexora tuition amount or fee label before publication')
        if not row.fee_is_indicative and not (row.fee_period or '').strip():
            raise HTTPException(422,'Finalized tuition requires an explicit billing period')
        if values.get('fees_approved') is True:
            row.fees_approved_by,row.fees_approved_at=user.id,utcnow()
    else:
        row.fees_approved_by,row.fees_approved_at=None,None
    if row.honours_verified and not (row.honours_route or '').strip():
        raise HTTPException(422,'Verified Honours route text is required')
    if row.curriculum_verified and not row.curriculum:raise HTTPException(422,'Verified curriculum text is required')
    if row.eligibility_verified and not row.eligibility:raise HTTPException(422,'Verified eligibility text is required')
    row.updated_by,row.updated_at=user.id,utcnow()
    commit(db)
    return {'id':row.id}
class ContactConfiguration(CleanBody):
    contact_note:str|None=Field(default=None,max_length=1000)
    address:str = Field(default='',max_length=1000)
    phone:str = Field(default='',max_length=1000)
    email:str = Field(default='',max_length=1000)
    office_hours:str = Field(default='',max_length=1000)
@router.post('/admin/site-contact')
def configure_contact(body:ContactConfiguration,user=Depends(admin_role),db:Session=Depends(get_db)):
    from .models import SiteSetting
    for key,value in body.model_dump(exclude_unset=True).items():
        value=value or ''
        row=db.get(SiteSetting,key)
        if row:row.value=value
        else:db.add(SiteSetting(key=key,value=value))
    commit(db)
    return {'ok':True}

from .models import HallTicket
class HallTicketBody(BaseModel):
    student_id:int=Field(gt=0)
    examination_id:int=Field(gt=0)
@router.post('/admin/hall-tickets',status_code=201)
def authorize_hall_ticket(body:HallTicketBody,user=Depends(admin_role),db:Session=Depends(get_db)):
    exam=get_or_404(db,Examination,body.examination_id)
    subject=get_or_404(db,Subject,exam.subject_id)
    roster_check(db,subject,body.student_id)
    if not exam.published:raise HTTPException(409,'Publish the examination schedule before authorization')
    row=HallTicket(**body.model_dump(),authorized_by=user.id)
    db.add(row);commit(db)
    return {'id':row.id}

@router.get('/student/hall-tickets/{ticket_id}/pdf')
def hall_ticket_pdf(ticket_id:int,user=Depends(student_role),db:Session=Depends(get_db)):
    from io import BytesIO
    from xml.sax.saxutils import escape
    from fastapi import Response
    from reportlab.lib import colors
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,Table,TableStyle
    student=own_student(db,user)
    ticket=db.scalar(select(HallTicket).where(HallTicket.id==ticket_id,HallTicket.student_id==student.id)) if student else None
    if not ticket:raise HTTPException(404,'Authorized hall ticket not found')
    exam=get_or_404(db,Examination,ticket.examination_id)
    if not exam.published:raise HTTPException(404,'Published examination not found')
    subject=get_or_404(db,Subject,exam.subject_id)
    styles=getSampleStyleSheet();p=lambda text:Paragraph(escape(str(text)),styles['BodyText'])
    stream=BytesIO();doc=SimpleDocTemplate(stream,leftMargin=42,rightMargin=42,topMargin=42,bottomMargin=42,title='Nexora hall ticket')
    rows=[['Student',user.name],['Enrollment',student.enrollment_no],['Examination',exam.title],['Course',subject.code+' - '+subject.name],['Date',exam.exam_date.isoformat()],['Time',f'{exam.start_time:%H:%M} - {exam.end_time:%H:%M}'],['Room',exam.room],['Authorization',str(ticket.id)+' / '+ticket.authorized_at.strftime('%d %b %Y')]]
    table=Table([[p(k),p(v)] for k,v in rows],colWidths=[115,380]);table.setStyle(TableStyle([('BACKGROUND',(0,0),(0,-1),colors.HexColor('#edf2f7')),('GRID',(0,0),(-1,-1),.5,colors.HexColor('#d7e0eb')),('VALIGN',(0,0),(-1,-1),'TOP'),('LEFTPADDING',(0,0),(-1,-1),10),('TOPPADDING',(0,0),(-1,-1),10),('BOTTOMPADDING',(0,0),(-1,-1),10)]))
    def white_page(canvas,document):
        canvas.saveState();canvas.setFillColor(colors.white);canvas.rect(0,0,*document.pagesize,fill=1,stroke=0);canvas.restoreState()
    doc.build([Paragraph('NEXORA',styles['Title']),Paragraph('Hall Ticket',styles['Heading2']),Spacer(1,15),table,Spacer(1,15),p('Exam entry authorized by an administrator. Confirm current examination instructions with the college.')],onFirstPage=white_page,onLaterPages=white_page)
    return Response(stream.getvalue(),media_type='application/pdf',headers={'Content-Disposition':f'attachment; filename="nexora-hall-ticket-{ticket_id}.pdf"','Cache-Control':'private, no-store'})
