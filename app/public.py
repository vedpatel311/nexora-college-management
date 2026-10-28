"""Public site routes and contact enquiries."""
import secrets
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session
from .database import get_db
from .models import Enquiry
from .main import ROOT, require_role

router = APIRouter()

@router.get('/about', include_in_schema=False)
def about(db:Session=Depends(get_db)):
    from .course_content import render_course_cards
    courses=public_courses(db)
    html=(ROOT/'frontend/about.html').read_text().replace('<!-- ABOUT_PROGRAMMES -->',render_course_cards(courses))
    return HTMLResponse(html)

@router.get('/courses', include_in_schema=False)
def courses(db:Session=Depends(get_db)):
    from .course_content import render_course_cards
    html=(ROOT/'frontend/courses.html').read_text().replace('<!-- COURSE_CARDS -->',render_course_cards(public_courses(db),show_fees=True))
    return HTMLResponse(html)

@router.get('/courses/{slug}', include_in_schema=False)
def course(slug: str,db:Session=Depends(get_db)):
    from .models import PublicCourse,Programme
    from .course_content import render_course
    if slug not in ('bca','mca','bsc-it','msc-it'):
        raise HTTPException(404,'Course not found')
    course=db.scalar(select(PublicCourse).where(PublicCourse.slug==slug))
    if course is None:raise HTTPException(404,'Course not found')
    programme=db.get(Programme,course.programme_id) if course.programme_id else None
    template=(ROOT/'frontend'/f'course-{slug}.html').read_text()
    html=template.replace('<!-- COURSE_CONTENT -->',render_course(course,programme.semesters if programme else None))
    from html import escape
    html=html.replace('__COURSE_TITLE__',escape(course.name))
    return HTMLResponse(html,headers={'Cache-Control':'no-cache'})

@router.get('/contact', include_in_schema=False)
def contact(db:Session=Depends(get_db)):
    from .models import SiteSetting
    from .contact_content import render_contact_details
    settings={row.key:row.value for row in db.scalars(select(SiteSetting))}
    html=(ROOT/'frontend/contact.html').read_text().replace('<!-- CONTACT_DETAILS -->',render_contact_details(settings))
    return HTMLResponse(html)

from .inquiry_service import EnquiryBody
from .security import public_limit

@router.post('/api/enquiries',status_code=201,dependencies=[Depends(public_limit('inquiry',20))])
def enquiry(body:EnquiryBody,request:Request,db:Session=Depends(get_db)):
    from .inquiry_service import submit
    key=request.headers.get('Idempotency-Key','')
    if len(key)>128:raise HTTPException(422,'Invalid submission key')
    return submit(db,body,key)

@router.get('/api/admin/enquiries')
def enquiries(user=Depends(require_role('admin')), db: Session = Depends(get_db)):
    from .inquiry_service import serialize
    return [serialize(row) for row in db.scalars(select(Enquiry).order_by(Enquiry.id.desc()).limit(200))]

@router.get('/login',include_in_schema=False)
def login_page():
    return FileResponse(ROOT/'frontend/login.html')

@router.get('/admissions',include_in_schema=False)
def admissions_page():
    return FileResponse(ROOT/'frontend/admissions.html')

@router.get('/api/courses')
def public_courses(db:Session=Depends(get_db)):
    from .models import PublicCourse, Programme
    rows=db.execute(select(PublicCourse,Programme.semesters).outerjoin(Programme,PublicCourse.programme_id==Programme.id).order_by(PublicCourse.id)).all()
    from .course_content import course_data
    return [course_data(c,semesters) for c,semesters in rows]

@router.get('/api/site-contact')
def contact_settings(db:Session=Depends(get_db)):
    from .models import SiteSetting
    return {row.key:row.value for row in db.scalars(select(SiteSetting))}


class EnquiryReview(BaseModel):
    note:str=Field(default='',max_length=1000)

@router.post('/api/admin/enquiries/{enquiry_id}/review')
def review_enquiry(enquiry_id:int,body:EnquiryReview,user=Depends(require_role('admin')),db:Session=Depends(get_db)):
    from .inquiry_service import transition,StatusBody
    row=db.scalar(select(Enquiry).where(Enquiry.id==enquiry_id).with_for_update())
    if not row:raise HTTPException(404,'Inquiry not found')
    if row.reviewed_at:return {'id':row.id,'status':'reviewed','reviewed_at':row.reviewed_at}
    data=transition(db,enquiry_id,StatusBody(status='resolved',note=body.note),user)
    return {**data,'status':'reviewed'}
