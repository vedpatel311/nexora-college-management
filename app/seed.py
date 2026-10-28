"""Explicit development-only seed; run locally after setting DEMO_PASSWORD."""
import os
from sqlalchemy import select
from .database import Base, engine, SessionLocal
from .models import User, Programme, Subject, Student, FacultyAssignment
from pwdlib import PasswordHash

def main():
    from .settings import production
    if production():raise SystemExit('Local demo seeding is disabled in production. Use the guarded hosted administrator bootstrap.')
    pwd = os.getenv('DEMO_PASSWORD', '')
    if len(pwd) < 12:
        raise SystemExit('Set DEMO_PASSWORD to a unique password of at least 12 characters before seeding.')
    from alembic.config import Config
    from alembic import command
    command.upgrade(Config("alembic.ini"), "head")
    with SessionLocal() as db:
        if db.scalar(select(User.id).limit(1)):
            raise SystemExit('Database already has users. Seed only a fresh local demo database.')
        hasher = PasswordHash.recommended()
        users = [User(name=name, email=email, role=role, password_hash=hasher.hash(pwd)) for name,email,role in [
            ('Demo Administrator','admin@nexora.test','admin'),
            ('Demo Faculty','faculty@nexora.test','faculty'),
            ('Demo Student','student@nexora.test','student')]]
        db.add_all(users)
        programme = Programme(code='MCA', name='Master of Computer Applications', semesters=4)
        db.add(programme)
        db.flush()
        subjects = [Subject(programme_id=programme.id, code='MCA101', name='Database Management Systems', semester=1), Subject(programme_id=programme.id, code='MCA102', name='Programming Fundamentals', semester=1)]
        db.add_all(subjects)
        db.flush()
        db.add(Student(user_id=users[2].id, programme_id=programme.id, enrollment_no='NXDEMO001', semester=1))
        db.add(FacultyAssignment(faculty_id=users[1].id, subject_id=subjects[0].id))
        db.commit()
    print('Demo accounts created: admin@nexora.test, faculty@nexora.test, student@nexora.test (using DEMO_PASSWORD).')

if __name__ == '__main__':
    main()
