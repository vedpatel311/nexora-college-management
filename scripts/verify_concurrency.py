"""Concurrent admissions and email claims on an EMPTY local disposable MySQL/TiDB database.

Run: python -m scripts.verify_concurrency --database-url mysql+pymysql://root@127.0.0.1:4000/scratch
No email is delivered: queue jobs are claimed but never sent.
"""
import argparse
import os
from concurrent.futures import ThreadPoolExecutor
from cryptography.fernet import Fernet


def run(database_url):
    os.environ.update({'DATABASE_URL':database_url,'APP_ENV':'development','DEPLOYMENT_PLATFORM':'local','EMAIL_MODE':'capture',
        'EMAIL_ENABLED':'false','EMAIL_RECIPIENT_POLICY':'public','MAIL_ENCRYPTION_KEY':Fernet.generate_key().decode()})
    from sqlalchemy import func,inspect,select
    from app.database import SessionLocal,engine
    assert engine.url.host=='127.0.0.1' and not inspect(engine).get_table_names(),'Refusing a non-local or non-empty database'
    from app import models
    from app.admission_service import decision,submit
    from app.admissions import ApplicationBody,ReviewBody
    from app.email_worker import claim
    from app.migrate import upgrade
    upgrade();upgrade()
    with SessionLocal.begin() as db:
        admin=models.User(name='SYNTHETIC Admin',email='admin@example.com',role='admin',password_hash='unusable')
        db.add(admin);db.flush();admin_id=admin.id
        course_id=db.scalar(select(models.PublicCourse.id).where(models.PublicCourse.slug=='bca'))
    def parallel(function,items):
        with ThreadPoolExecutor(5) as pool:return list(pool.map(function,items))
    def apply(number):
        address=f'applicant{number}@example.com'
        with SessionLocal() as db:
            return submit(db,ApplicationBody(name='SYNTHETIC Applicant',email=address,phone='9876543210',course_id=course_id),address)['reference']
    def approve(identifier):
        with SessionLocal() as db:return decision(db,identifier,ReviewBody(decision='approved'),db.get(models.User,admin_id))
    assert len(set(parallel(apply,[0]*10)))==1,'Repeated submission created duplicates'
    assert len(set(parallel(apply,range(1,16))))==15,'Application references collided'
    with SessionLocal() as db:applications=list(db.scalars(select(models.Admission.id).order_by(models.Admission.id)))
    assert len(applications)==16
    repeated=parallel(approve,[applications[0]]*10)
    assert sum(not r['already_processed'] for r in repeated)==1,'Approval ran more than once'
    assert len({r['student_id'] for r in parallel(approve,applications)})==16,'Student IDs collided'
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(models.Enrollment))==16
        queued=db.scalar(select(func.count()).select_from(models.EmailOutbox))
    claimed=[job.id for job in parallel(lambda _:claim(),range(queued+10)) if job]
    assert len(claimed)==len(set(claimed))==queued,'An email was claimed twice or missed'
    print(f'PASS: 16 applications, 16 unique enrollments and {queued} emails, each processed exactly once')
    engine.dispose()


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--database-url',required=True)
    run(parser.parse_args().database_url)
