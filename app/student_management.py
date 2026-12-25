"""Student management endpoints; existing academic APIs and admission routes stay intact."""
from typing import Literal,Annotated
from fastapi import APIRouter,Depends,HTTPException,Query,Response
from sqlalchemy import select,func
from sqlalchemy.exc import IntegrityError
from .database import get_db
from .models import Student,User,Programme,Admission,AdmissionHistory,Enrollment,AdmissionCycle,StudentHistory,utcnow
from .security import require_role,rate_limit
from . import student_service as service
from .student_schemas import (StudentPage,StudentProfile,StudentStatistics,FacultyPage,FacultyStudent,
    AdminProfileUpdate,ContactUpdate,EnrollmentUpdate,StatusUpdate,DocumentUpdate,VersionedReason,AuditEntry)

router=APIRouter(prefix='/api')
admin=require_role('admin');student=require_role('student');faculty=require_role('faculty')


def filters(q:str=Query('',max_length=120),programme_id:int|None=Query(None,gt=0),
    semester:int|None=Query(None,ge=1,le=100),batch:str|None=Query(None,max_length=40),
    status:Literal['pending','active','on_hold','graduated','withdrawn']|None=None,
    academic_year:str|None=Query(None,pattern=r'^\d{4}-\d{4}$')):
    return {'q':q.strip(),'programme_id':programme_id,'semester':semester,'batch':batch,'status':status,'academic_year':academic_year}


def paging(page:int=Query(1,ge=1,le=100000),per_page:int=Query(25,ge=1,le=100),
    sort:Literal['name','enrollment_no','semester','batch','created_at','roll_number']='enrollment_no',
    direction:Literal['asc','desc']='asc'):
    return {'page':page,'per_page':per_page,'sort':sort,'direction':direction}


@router.get('/admin/students',response_model=StudentPage)
def list_students(user=Depends(admin),db=Depends(get_db),search=Depends(filters),page=Depends(paging)):
    return service.list_students(db,**search,**page)


@router.get('/admin/students/statistics',response_model=StudentStatistics)
def statistics(user=Depends(admin),db=Depends(get_db)):
    return service.statistics(db)


@router.get('/admin/students/options')
def options(user=Depends(admin),db=Depends(get_db)):
    return {'programmes':[{'id':p.id,'name':p.name,'code':p.code,'semesters':p.semesters} for p in db.scalars(select(Programme).order_by(Programme.code))],
        'batches':list(db.scalars(select(Student.batch).where(Student.batch.is_not(None)).distinct().order_by(Student.batch).limit(500))),
        'statuses':service.TRANSITIONS}


@router.get('/admin/students/export')
def export(user=Depends(admin),db=Depends(get_db),search=Depends(filters)):
    rate_limit(db,'student_export',str(user.id),5,3600)
    content=service.csv_export(db,user,**search)
    return Response(content,media_type='text/csv; charset=utf-8',headers={
        'Content-Disposition':'attachment; filename="nexora-students.csv"','Cache-Control':'private, no-store','X-Content-Type-Options':'nosniff'})


@router.get('/admin/student-reconciliation')
def reconciliation_candidates(page:int=Query(1,ge=1),user=Depends(admin),db=Depends(get_db)):
    query=select(Admission,User,Student).outerjoin(User,User.email==Admission.email).outerjoin(Student,Student.user_id==User.id).where(Admission.status=='approved',Admission.student_id.is_(None))
    total=db.scalar(select(func.count()).select_from(query.subquery()))
    items=[]
    for record,account,row in db.execute(query.order_by(Admission.id).offset((page-1)*25).limit(25)):
        conflict=db.scalar(select(Admission.id).where(Admission.student_id==row.id)) if row else None
        items.append({'id':record.id,'reference':record.reference,'name':record.name,
            'account_status':account.account_status if account and account.role=='student' else None,
            'enrollment_no':row.enrollment_no if row else None,'version':row.version if row else 1,
            'can_link':bool(account and account.role=='student' and record.programme_id and record.cycle_id and not conflict and (not row or row.programme_id==record.programme_id))})
    return {'items':items,'total':total,'page':page,'per_page':25}


@router.get('/admin/students/{student_id}',response_model=StudentProfile)
def detail(student_id:int,user=Depends(admin),db=Depends(get_db)):
    return service.profile(db,service.get_student(db,student_id))


@router.get('/admin/students/{student_id}/history')
def history(student_id:int,page:int=Query(1,ge=1),per_page:int=Query(25,ge=1,le=100),user=Depends(admin),db=Depends(get_db)):
    service.get_student(db,student_id)
    query=select(StudentHistory).where(StudentHistory.student_id==student_id)
    total=db.scalar(select(func.count()).select_from(query.subquery()))
    items=[AuditEntry.model_validate({key:getattr(row,key) for key in AuditEntry.model_fields}).model_dump() for row in db.scalars(query.order_by(StudentHistory.id.desc()).offset((page-1)*per_page).limit(per_page))]
    return {'items':items,'total':total,'page':page,'per_page':per_page}


@router.get('/admin/students/{student_id}/admission-history')
def admission_history(student_id:int,user=Depends(admin),db=Depends(get_db)):
    service.get_student(db,student_id)
    record=db.scalar(select(Admission).where(Admission.student_id==student_id))
    if not record:return {'items':[],'admission_id':None}
    return {'admission_id':record.id,'items':[{'from':h.previous_status,'to':h.new_status,'actor_id':h.admin_id,'reason':h.reason,'created_at':h.created_at} for h in db.scalars(select(AdmissionHistory).where(AdmissionHistory.admission_id==record.id).order_by(AdmissionHistory.id))]}


@router.post('/admin/students/{student_id}/profile',response_model=StudentProfile)
def update_profile(student_id:int,body:AdminProfileUpdate,user=Depends(admin),db=Depends(get_db)):
    return service.update_profile(db,service.get_student(db,student_id,lock=True),body,user,admin=True)


@router.post('/admin/students/{student_id}/enrollment',response_model=StudentProfile)
def update_enrollment(student_id:int,body:EnrollmentUpdate,user=Depends(admin),db=Depends(get_db)):
    return service.update_enrollment(db,service.get_student(db,student_id,lock=True),body,user)


@router.post('/admin/students/{student_id}/status',response_model=StudentProfile)
def update_status(student_id:int,body:StatusUpdate,user=Depends(admin),db=Depends(get_db)):
    return service.change_status(db,service.get_student(db,student_id,lock=True),body,user)


@router.post('/admin/students/{student_id}/documents',response_model=StudentProfile)
def documents(student_id:int,body:DocumentUpdate,user=Depends(admin),db=Depends(get_db)):
    return service.verify_documents(db,service.get_student(db,student_id,lock=True),body,user)


@router.post('/admin/students/{student_id}/reconcile',response_model=StudentProfile)
def reconcile(student_id:int,body:VersionedReason,user=Depends(admin),db=Depends(get_db)):
    return service.reconcile_profile(db,service.get_student(db,student_id,lock=True),body,user)


@router.post('/student/profile/contact',response_model=StudentProfile)
def contact(body:ContactUpdate,user=Depends(student),db=Depends(get_db)):
    rate_limit(db,'student_contact_edit',str(user.id),30,3600)
    row=service.own_student(db,user)
    return service.update_profile(db,service.get_student(db,row.id,lock=True),body,user)


@router.get('/faculty/students',response_model=FacultyPage)
def faculty_students(user=Depends(faculty),db=Depends(get_db),search=Depends(filters),page=Depends(paging)):
    return service.list_students(db,faculty=user,**search,**page)


@router.get('/faculty/students/{student_id}',response_model=FacultyStudent)
def faculty_detail(student_id:int,user=Depends(faculty),db=Depends(get_db)):
    match=db.execute(service.query_students(faculty=user).where(Student.id==student_id)).first()
    if not match:raise HTTPException(404,'Student is outside your assigned teaching scope')
    return service.faculty_data(*match)


# Explicit reconciliation, never an automatic migration/repair. Reuses only an
# existing registered student account and preserves its credentials/activation.
class LinkLegacyBody(VersionedReason):
    pass


@router.post('/admin/admissions/{application_id}/reconcile-student')
def link_legacy(application_id:int,body:LinkLegacyBody,user=Depends(admin),db=Depends(get_db)):
    from .admission_service import student_identifier
    record=db.scalar(select(Admission).where(Admission.id==application_id).with_for_update())
    if not record or record.status!='approved':raise HTTPException(409,'An approved legacy admission is required')
    if record.student_id:
        return {'student_id':record.student_id,'already_linked':True}
    account=db.scalar(select(User).where(User.email==record.email).with_for_update())
    if not account or account.role!='student':raise HTTPException(409,'An existing registered student account is required; no account or password was created')
    programme=db.get(Programme,record.programme_id) if record.programme_id else None
    cycle=db.get(AdmissionCycle,record.cycle_id) if record.cycle_id else None
    if not programme or not cycle:raise HTTPException(409,'Review the admission programme and cycle before linking')
    row=db.scalar(select(Student).where(Student.user_id==account.id).with_for_update())
    if row:
        service.check_version(row,body.expected_version)
        if row.programme_id!=programme.id or db.scalar(select(Admission.id).where(Admission.student_id==row.id)):
            raise HTTPException(409,'Student already has a conflicting programme or admission link')
    else:
        if body.expected_version!=1:raise HTTPException(409,'No student profile exists at that version')
        row=Student(user_id=account.id,programme_id=programme.id,enrollment_no=student_identifier(db,cycle),semester=1,created_by=user.id)
        db.add(row)
        try:db.flush()
        except IntegrityError:
            db.rollback();raise HTTPException(409,'Profile creation conflicted with an existing record') from None
    record.student_id=row.id
    if db.scalar(select(Enrollment.id).where(Enrollment.student_id==row.id,Enrollment.cycle_id==cycle.id)):
        db.rollback();raise HTTPException(409,'An enrollment in this cycle already exists; review its admission linkage')
    db.add(Enrollment(admission_id=record.id,student_id=row.id,programme_id=programme.id,cycle_id=cycle.id,enrolled_by=user.id))
    service.touched(row,user);service.audit(db,row,user,'legacy_admission_linked',['admission_link'],body.reason)
    service.commit(db)
    return {'student_id':row.id,'already_linked':False}
