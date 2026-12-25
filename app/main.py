import hashlib
import os
import secrets
from datetime import datetime, timedelta, timezone
from typing import Literal
from pathlib import Path
from fastapi import FastAPI, Depends, HTTPException, Request, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, EmailStr, Field, field_validator
from email_validator import validate_email, EmailNotValidError
from pwdlib import PasswordHash
from sqlalchemy import select, func
from sqlalchemy.orm import Session as DBSession
from .database import Base, engine, get_db
from .models import User, Session, Programme, Student, Subject, FacultyAssignment, Admission, utcnow

from contextlib import asynccontextmanager
from .settings import validate_production,production
@asynccontextmanager
async def lifespan(app):
    validate_production()
    from .database import SessionLocal
    from .settings import platform
    processor=None;limiter=None;previous_tokens=None
    if production() and platform()=='render':
        import anyio.to_thread
        limiter=anyio.to_thread.current_default_thread_limiter()
        previous_tokens=limiter.total_tokens;limiter.total_tokens=int(os.getenv('WEB_THREAD_TOKENS','4'))
    if os.getenv('EMAIL_PROCESSING','opportunistic' if platform()=='render' else 'worker')=='opportunistic':
        from .opportunistic_mail import OpportunisticMailer
        processor=OpportunisticMailer(SessionLocal)
    app.state.email_processor=processor
    if processor:processor.kick()
    try:yield
    finally:
        if processor:await processor.close()
        app.state.email_processor=None
        if limiter:limiter.total_tokens=previous_tokens
app = FastAPI(title='Nexora CMS API', version='0.1.0', lifespan=lifespan,
              docs_url=None if production() else '/docs', redoc_url=None if production() else '/redoc',
              openapi_url=None if production() else '/openapi.json')
from .deployment_security import configure_security
configure_security(app)
ROOT = Path(__file__).resolve().parent.parent
app.mount('/assets', StaticFiles(directory=ROOT / 'frontend'), name='assets')
from .security import passwords,COOKIE,hash_token,current_auth,require_role
from .auth_api import router as auth_router,LoginBody
app.include_router(auth_router)

@app.get('/')
def home():
    return FileResponse(ROOT / 'frontend' / 'index.html')

@app.get('/portal')
def portal():
    return FileResponse(ROOT / 'frontend' / 'portal.html')

@app.get('/api/health')
def health(db: DBSession = Depends(get_db)):
    from sqlalchemy.exc import SQLAlchemyError
    try:
        db.execute(select(1))
        if production():
            from .migrate import schema_current
            if not schema_current(db):raise HTTPException(503,'Database migration required')
        return {'status': 'ok'}
    except SQLAlchemyError:
        raise HTTPException(503,'Database unavailable') from None

@app.get('/api/auth/me')
def me(auth=Depends(current_auth)):
    user, session = auth
    return {'name': user.name, 'email': user.email, 'role': user.role, 'csrf_token': session.csrf_token}

@app.post('/api/auth/logout')
def logout(response: Response, auth=Depends(current_auth), db: DBSession = Depends(get_db)):
    _, session = auth
    db.delete(session)
    db.commit()
    response.delete_cookie(COOKIE, path='/')
    return {'ok': True}

@app.get('/api/dashboard/admin')
def admin_dashboard(user=Depends(require_role('admin')), db: DBSession = Depends(get_db)):
    return {'pending_admissions': db.scalar(select(func.count()).select_from(Admission).where(Admission.status == 'pending')), 'students': db.scalar(select(func.count()).select_from(Student)), 'faculty': db.scalar(select(func.count()).select_from(User).where(User.role == 'faculty')), 'programmes': db.scalar(select(func.count()).select_from(Programme)), 'subjects': db.scalar(select(func.count()).select_from(Subject))}

@app.get('/api/dashboard/faculty')
def faculty_dashboard(user=Depends(require_role('faculty')), db: DBSession = Depends(get_db)):
    assignments = db.execute(select(Subject.code, Subject.name, Subject.semester).join(FacultyAssignment, FacultyAssignment.subject_id == Subject.id).where(FacultyAssignment.faculty_id == user.id)).all()
    return {'assignments': [{'code': a.code, 'name': a.name, 'semester': a.semester} for a in assignments]}

@app.get('/api/dashboard/student')
def student_dashboard(user=Depends(require_role('student')), db: DBSession = Depends(get_db)):
    row = db.execute(select(Student.enrollment_no, Student.semester, Programme.name, Programme.id).join(Programme, Programme.id == Student.programme_id).where(Student.user_id == user.id)).first()
    if not row:
        return {'enrollment_no': None, 'semester': None, 'programme': None, 'subjects': []}
    subjects = db.execute(select(Subject.code, Subject.name).where(Subject.programme_id == row.id, Subject.semester == row.semester)).all()
    return {'enrollment_no': row.enrollment_no, 'semester': row.semester, 'programme': row.name, 'subjects': [{'code': s.code, 'name': s.name} for s in subjects]}

from .admissions import router as admissions_router
app.include_router(admissions_router)

from .public import router as public_router
app.include_router(public_router)

from .academics import router as academic_router
app.include_router(academic_router)

@app.get('/portal/student', include_in_schema=False)
@app.get('/portal/student/{section}', include_in_schema=False)
def student_portal(section: str = 'dashboard'):
    if section not in ('dashboard','profile','subjects','attendance','timetable','fees','exams','results','notices','downloads'):
        raise HTTPException(404, 'Page not found')
    return FileResponse(ROOT / 'frontend' / 'student.html')

@app.get('/portal/{role}', include_in_schema=False)
@app.get('/portal/{role}/{section}', include_in_schema=False)
def staff_portal(role: str, section: str = 'dashboard'):
    if role not in ('admin','faculty'):
        raise HTTPException(404, 'Page not found')
    return FileResponse(ROOT / 'frontend' / 'staff.html')

from .assistant import router as assistant_router
app.include_router(assistant_router)

from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
@app.exception_handler(RequestValidationError)
async def safe_validation_error(request,exc):
    return JSONResponse(status_code=422,content={'detail':[{'loc':list(e['loc']),'msg':e['msg'],'type':e['type']} for e in exc.errors()]})

from .inquiry_service import router as inquiry_router
from .notification_api import router as notification_router
app.include_router(inquiry_router)
app.include_router(notification_router)

from .student_management import router as student_management_router
app.include_router(student_management_router)
