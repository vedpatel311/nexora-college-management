from datetime import date, datetime, timezone
from sqlalchemy import String, ForeignKey, DateTime, Boolean, Integer, UniqueConstraint, JSON, Date, Index, CheckConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from .database import Base

def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)

class User(Base):
    __tablename__ = 'users'
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(16), index=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    account_status: Mapped[str] = mapped_column(String(24), default='ACTIVE')
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

class Session(Base):
    __tablename__ = 'sessions'
    id: Mapped[int] = mapped_column(primary_key=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'))
    csrf_token: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    user: Mapped[User] = relationship()

class Programme(Base):
    __tablename__ = 'programmes'
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(20), unique=True)
    name: Mapped[str] = mapped_column(String(160))
    semesters: Mapped[int] = mapped_column(Integer)

class Subject(Base):
    __tablename__ = 'subjects'
    id: Mapped[int] = mapped_column(primary_key=True)
    programme_id: Mapped[int] = mapped_column(ForeignKey('programmes.id'))
    code: Mapped[str] = mapped_column(String(30), unique=True)
    name: Mapped[str] = mapped_column(String(160))
    semester: Mapped[int] = mapped_column(Integer)

class Student(Base):
    __tablename__ = 'students'
    __table_args__ = (CheckConstraint('semester >= 1',name='ck_student_semester_positive'),
        CheckConstraint("enrollment_status IN ('pending','active','on_hold','graduated','withdrawn')",name='ck_student_enrollment_status'),
        CheckConstraint("document_status IN ('pending','verified','needs_review')",name='ck_student_document_status'),
        Index('ix_students_directory','programme_id','semester','enrollment_status'))
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id'), unique=True)
    programme_id: Mapped[int] = mapped_column(ForeignKey('programmes.id'))
    enrollment_no: Mapped[str] = mapped_column(String(30), unique=True)
    semester: Mapped[int] = mapped_column(Integer, default=1)


    first_name: Mapped[str | None] = mapped_column(String(60))
    middle_name: Mapped[str | None] = mapped_column(String(60))
    last_name: Mapped[str | None] = mapped_column(String(60))
    date_of_birth: Mapped[date | None] = mapped_column(Date)
    gender: Mapped[str | None] = mapped_column(String(50))
    phone: Mapped[str | None] = mapped_column(String(30))
    address: Mapped[str | None] = mapped_column(String(500))
    city: Mapped[str | None] = mapped_column(String(80))
    state: Mapped[str | None] = mapped_column(String(80))
    postal_code: Mapped[str | None] = mapped_column(String(20))
    emergency_contact_name: Mapped[str | None] = mapped_column(String(120))
    emergency_contact_number: Mapped[str | None] = mapped_column(String(30))
    admission_date: Mapped[date | None] = mapped_column(Date)
    academic_year: Mapped[str | None] = mapped_column(String(9))
    batch: Mapped[str | None] = mapped_column(String(40),index=True)
    section: Mapped[str | None] = mapped_column(String(40))
    roll_number: Mapped[str | None] = mapped_column(String(40))
    roll_scope_key: Mapped[str | None] = mapped_column(String(64),unique=True)
    expected_graduation_year: Mapped[int | None] = mapped_column(Integer)
    enrollment_status: Mapped[str] = mapped_column(String(16),default='active',server_default='active')
    document_status: Mapped[str] = mapped_column(String(16),default='pending',server_default='pending')
    documents_verified_by: Mapped[int | None] = mapped_column(ForeignKey('users.id'))
    documents_verified_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime | None] = mapped_column(DateTime,default=utcnow)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_by: Mapped[int | None] = mapped_column(ForeignKey('users.id'))
    updated_by: Mapped[int | None] = mapped_column(ForeignKey('users.id'))
    version: Mapped[int] = mapped_column(Integer,default=1,server_default='1')
    __mapper_args__ = {'version_id_col':version,'version_id_generator':False}


class StudentHistory(Base):
    __tablename__ = 'student_history'
    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int | None] = mapped_column(ForeignKey('students.id'),index=True)
    actor_id: Mapped[int] = mapped_column(ForeignKey('users.id'))
    action: Mapped[str] = mapped_column(String(40))
    changed_fields: Mapped[list] = mapped_column(JSON)
    reason: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime,default=utcnow)


class FacultyAssignment(Base):
    __tablename__ = 'faculty_assignments'
    __table_args__ = (UniqueConstraint('faculty_id','subject_id'),)
    id: Mapped[int] = mapped_column(primary_key=True)
    faculty_id: Mapped[int] = mapped_column(ForeignKey('users.id'))
    subject_id: Mapped[int] = mapped_column(ForeignKey('subjects.id'))

class Admission(Base):
    __tablename__ = 'admissions'
    __table_args__ = (UniqueConstraint('email','cycle_id',name='uq_admission_email_cycle'),)
    id: Mapped[int] = mapped_column(primary_key=True)
    reference: Mapped[str] = mapped_column(String(32), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(255), index=True)
    phone: Mapped[str] = mapped_column(String(30))
    programme_id: Mapped[int | None] = mapped_column(ForeignKey('programmes.id'))
    public_course_id: Mapped[int | None] = mapped_column(ForeignKey('public_courses.id'))
    cycle_id: Mapped[int | None] = mapped_column(ForeignKey('admission_cycles.id'))
    submission_key: Mapped[str | None] = mapped_column(String(64), unique=True)
    request_fingerprint: Mapped[str | None] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(16), default='pending')
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey('users.id'))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime)
    review_note: Mapped[str | None] = mapped_column(String(1000))
    student_id: Mapped[int | None] = mapped_column(ForeignKey('students.id'), unique=True)
    enrolled_by: Mapped[int | None] = mapped_column(ForeignKey('users.id'))
    enrolled_at: Mapped[datetime | None] = mapped_column(DateTime)

class Enquiry(Base):
    __tablename__ = 'enquiries'
    id: Mapped[int] = mapped_column(primary_key=True)
    reference: Mapped[str] = mapped_column(String(32), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(255))
    phone: Mapped[str | None] = mapped_column(String(30))
    subject: Mapped[str | None] = mapped_column(String(160))
    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey('users.id'))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime)
    review_note: Mapped[str | None] = mapped_column(String(1000))
    status: Mapped[str] = mapped_column(String(16), default='open')
    submission_key: Mapped[str | None] = mapped_column(String(64), unique=True)
    request_fingerprint: Mapped[str | None] = mapped_column(String(64))
    message: Mapped[str] = mapped_column(String(3000))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

# Academic records are additive; the original foundation tables remain intact.
from datetime import date, time
from decimal import Decimal
from sqlalchemy import Date, Time, Numeric, Text, CheckConstraint

class Lecture(Base):
    __tablename__ = 'lectures'
    __table_args__ = (UniqueConstraint('subject_id','lecture_date','start_time'),)
    id: Mapped[int] = mapped_column(primary_key=True)
    subject_id: Mapped[int] = mapped_column(ForeignKey('subjects.id'))
    faculty_id: Mapped[int] = mapped_column(ForeignKey('users.id'))
    lecture_date: Mapped[date] = mapped_column(Date)
    start_time: Mapped[time] = mapped_column(Time)
    end_time: Mapped[time] = mapped_column(Time)
    room: Mapped[str] = mapped_column(String(60))
    class_type: Mapped[str] = mapped_column(String(20), default='Theory')
    created_by: Mapped[int] = mapped_column(ForeignKey('users.id'))

class Attendance(Base):
    __tablename__ = 'attendance'
    __table_args__ = (UniqueConstraint('lecture_id','student_id'),)
    id: Mapped[int] = mapped_column(primary_key=True)
    lecture_id: Mapped[int] = mapped_column(ForeignKey('lectures.id'))
    student_id: Mapped[int] = mapped_column(ForeignKey('students.id'))
    present: Mapped[bool] = mapped_column(Boolean)
    marked_by: Mapped[int] = mapped_column(ForeignKey('users.id'))
    marked_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

class FeeRecord(Base):
    __tablename__ = 'fee_records'
    __table_args__ = (CheckConstraint('amount >= 0'),)
    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey('students.id'))
    description: Mapped[str] = mapped_column(String(200))
    due_date: Mapped[date] = mapped_column(Date)
    amount: Mapped[Decimal] = mapped_column(Numeric(12,2))
    currency: Mapped[str] = mapped_column(String(3), default='INR')
    verified_by: Mapped[int | None] = mapped_column(ForeignKey('users.id'))
    verified_at: Mapped[datetime | None] = mapped_column(DateTime)
    verification_note: Mapped[str | None] = mapped_column(String(500))
    created_by: Mapped[int] = mapped_column(ForeignKey('users.id'))

class Examination(Base):
    __tablename__ = 'examinations'
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(160))
    subject_id: Mapped[int] = mapped_column(ForeignKey('subjects.id'))
    exam_date: Mapped[date] = mapped_column(Date)
    start_time: Mapped[time] = mapped_column(Time)
    end_time: Mapped[time] = mapped_column(Time)
    room: Mapped[str] = mapped_column(String(60))
    published: Mapped[bool] = mapped_column(Boolean, default=False)
    created_by: Mapped[int] = mapped_column(ForeignKey('users.id'))

class Assessment(Base):
    __tablename__ = 'assessments'
    __table_args__ = (CheckConstraint('maximum > 0'),)
    id: Mapped[int] = mapped_column(primary_key=True)
    subject_id: Mapped[int] = mapped_column(ForeignKey('subjects.id'))
    title: Mapped[str] = mapped_column(String(160))
    maximum: Mapped[Decimal] = mapped_column(Numeric(8,2))
    pass_mark: Mapped[Decimal] = mapped_column(Numeric(8,2))
    created_by: Mapped[int] = mapped_column(ForeignKey('users.id'))

class Mark(Base):
    __tablename__ = 'marks'
    __table_args__ = (UniqueConstraint('assessment_id','student_id'),)
    id: Mapped[int] = mapped_column(primary_key=True)
    assessment_id: Mapped[int] = mapped_column(ForeignKey('assessments.id'))
    student_id: Mapped[int] = mapped_column(ForeignKey('students.id'))
    score: Mapped[Decimal] = mapped_column(Numeric(8,2))
    status: Mapped[str] = mapped_column(String(16), default='draft')
    entered_by: Mapped[int] = mapped_column(ForeignKey('users.id'))
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime)
    published_by: Mapped[int | None] = mapped_column(ForeignKey('users.id'))
    published_at: Mapped[datetime | None] = mapped_column(DateTime)

class Notice(Base):
    __tablename__ = 'notices'
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(160))
    body: Mapped[str] = mapped_column(Text)
    audience: Mapped[str] = mapped_column(String(16))
    programme_id: Mapped[int | None] = mapped_column(ForeignKey('programmes.id'))
    semester: Mapped[int | None] = mapped_column(Integer)
    published_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    published_by: Mapped[int] = mapped_column(ForeignKey('users.id'))

class PublicCourse(Base):
    __tablename__ = 'public_courses'
    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(20), unique=True)
    accepts_applications: Mapped[bool] = mapped_column(Boolean, default=True)
    code: Mapped[str] = mapped_column(String(20), unique=True)
    name: Mapped[str] = mapped_column(String(160))
    description: Mapped[str] = mapped_column(Text)
    duration: Mapped[str | None] = mapped_column(String(80))
    fee_summary: Mapped[str | None] = mapped_column(String(160))
    tuition_amount_inr: Mapped[Decimal | None] = mapped_column(Numeric(12,2))
    fee_is_indicative: Mapped[bool] = mapped_column(Boolean, default=False)
    fee_period: Mapped[str | None] = mapped_column(String(80))
    fees_approved: Mapped[bool] = mapped_column(Boolean, default=False)
    fees_approved_by: Mapped[int | None] = mapped_column(ForeignKey('users.id'))
    fees_approved_at: Mapped[datetime | None] = mapped_column(DateTime)
    honours_route: Mapped[str | None] = mapped_column(String(200))
    honours_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    programme_id: Mapped[int | None] = mapped_column(ForeignKey('programmes.id'), unique=True)
    introduction: Mapped[str | None] = mapped_column(Text)
    degree_level: Mapped[str | None] = mapped_column(String(40))
    learning_areas: Mapped[list | None] = mapped_column(JSON)
    curriculum: Mapped[str | None] = mapped_column(Text)
    curriculum_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    practical_opportunities: Mapped[list | None] = mapped_column(JSON)
    career_paths: Mapped[list | None] = mapped_column(JSON)
    eligibility: Mapped[str | None] = mapped_column(Text)
    eligibility_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    image_path: Mapped[str | None] = mapped_column(String(255))
    image_alt: Mapped[str | None] = mapped_column(String(255))
    updated_by: Mapped[int | None] = mapped_column(ForeignKey('users.id'))
    updated_at: Mapped[datetime | None] = mapped_column(DateTime)

class SiteSetting(Base):
    __tablename__ = 'site_settings'
    key: Mapped[str] = mapped_column(String(40), primary_key=True)
    value: Mapped[str] = mapped_column(String(1000))

class HallTicket(Base):
    __tablename__ = 'hall_tickets'
    __table_args__ = (UniqueConstraint('student_id','examination_id'),)
    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey('students.id'))
    examination_id: Mapped[int] = mapped_column(ForeignKey('examinations.id'))
    authorized_by: Mapped[int] = mapped_column(ForeignKey('users.id'))
    authorized_at: Mapped[datetime] = mapped_column(DateTime,default=utcnow)

# Admission/account lifecycle and durable notification infrastructure.
class AdmissionCycle(Base):
    __tablename__='admission_cycles'
    id: Mapped[int]=mapped_column(primary_key=True)
    code: Mapped[str]=mapped_column(String(20),unique=True)
    name: Mapped[str]=mapped_column(String(120))
    active: Mapped[bool]=mapped_column(Boolean,default=True)
    opens_at: Mapped[datetime|None]=mapped_column(DateTime)
    closes_at: Mapped[datetime|None]=mapped_column(DateTime)

class NumberSequence(Base):
    __tablename__='number_sequences'
    name: Mapped[str]=mapped_column(String(80),primary_key=True)
    value: Mapped[int]=mapped_column(Integer,default=0)

class AdmissionHistory(Base):
    __tablename__='admission_history'
    id: Mapped[int]=mapped_column(primary_key=True)
    admission_id: Mapped[int]=mapped_column(ForeignKey('admissions.id'),index=True)
    reference: Mapped[str]=mapped_column(String(32))
    previous_status: Mapped[str|None]=mapped_column(String(16))
    new_status: Mapped[str]=mapped_column(String(16))
    admin_id: Mapped[int|None]=mapped_column(ForeignKey('users.id'))
    reason: Mapped[str|None]=mapped_column(String(1000))
    applicant_message: Mapped[str|None]=mapped_column(String(1000))
    created_at: Mapped[datetime]=mapped_column(DateTime,default=utcnow)

class Enrollment(Base):
    __tablename__='enrollments'
    __table_args__=(UniqueConstraint('student_id','cycle_id'),)
    id: Mapped[int]=mapped_column(primary_key=True)
    admission_id: Mapped[int]=mapped_column(ForeignKey('admissions.id'),unique=True)
    student_id: Mapped[int]=mapped_column(ForeignKey('students.id'))
    programme_id: Mapped[int]=mapped_column(ForeignKey('programmes.id'))
    cycle_id: Mapped[int]=mapped_column(ForeignKey('admission_cycles.id'))
    enrolled_by: Mapped[int|None]=mapped_column(ForeignKey('users.id'))
    created_at: Mapped[datetime]=mapped_column(DateTime,default=utcnow)

class AccountToken(Base):
    __tablename__='account_tokens'
    id: Mapped[int]=mapped_column(primary_key=True)
    user_id: Mapped[int]=mapped_column(ForeignKey('users.id'),index=True)
    purpose: Mapped[str]=mapped_column(String(16))
    token_hash: Mapped[str]=mapped_column(String(64),unique=True)
    expires_at: Mapped[datetime]=mapped_column(DateTime,index=True)
    used_at: Mapped[datetime|None]=mapped_column(DateTime)
    created_at: Mapped[datetime]=mapped_column(DateTime,default=utcnow)

class EmailOutbox(Base):
    __tablename__='email_outbox'
    id: Mapped[int]=mapped_column(primary_key=True)
    event_key: Mapped[str]=mapped_column(String(160),unique=True)
    recipient: Mapped[str]=mapped_column(String(255))
    template: Mapped[str]=mapped_column(String(40))
    encrypted_payload: Mapped[str]=mapped_column(Text)
    status: Mapped[str]=mapped_column(String(16),default='QUEUED',index=True)
    attempts: Mapped[int]=mapped_column(Integer,default=0)
    retry_limit: Mapped[int]=mapped_column(Integer,default=5)
    available_at: Mapped[datetime]=mapped_column(DateTime,default=utcnow,index=True)
    locked_at: Mapped[datetime|None]=mapped_column(DateTime)
    claim_id: Mapped[str|None]=mapped_column(String(64))
    sent_at: Mapped[datetime|None]=mapped_column(DateTime)
    last_error: Mapped[str|None]=mapped_column(String(160))
    delivery_mode: Mapped[str|None]=mapped_column(String(16))
    created_at: Mapped[datetime]=mapped_column(DateTime,default=utcnow)

class AdminNotification(Base):
    __tablename__='admin_notifications'
    id: Mapped[int]=mapped_column(primary_key=True)
    event_key: Mapped[str]=mapped_column(String(160),unique=True)
    kind: Mapped[str]=mapped_column(String(24))
    record_id: Mapped[int]=mapped_column(Integer)
    title: Mapped[str]=mapped_column(String(160))
    created_at: Mapped[datetime]=mapped_column(DateTime,default=utcnow)
    read_by: Mapped[int|None]=mapped_column(ForeignKey('users.id'))
    read_at: Mapped[datetime|None]=mapped_column(DateTime)

class InquiryHistory(Base):
    __tablename__='inquiry_history'
    id: Mapped[int]=mapped_column(primary_key=True)
    enquiry_id: Mapped[int]=mapped_column(ForeignKey('enquiries.id'),index=True)
    previous_status: Mapped[str|None]=mapped_column(String(16))
    new_status: Mapped[str]=mapped_column(String(16))
    admin_id: Mapped[int|None]=mapped_column(ForeignKey('users.id'))
    note: Mapped[str|None]=mapped_column(String(1000))
    created_at: Mapped[datetime]=mapped_column(DateTime,default=utcnow)

class RateBucket(Base):
    __tablename__='rate_buckets'
    key: Mapped[str]=mapped_column(String(64),primary_key=True)
    count: Mapped[int]=mapped_column(Integer,default=0)
    expires_at: Mapped[datetime]=mapped_column(DateTime,index=True)

from sqlalchemy import event
@event.listens_for(StudentHistory,'before_update')
@event.listens_for(StudentHistory,'before_delete')
@event.listens_for(AdmissionHistory,'before_update')
@event.listens_for(AdmissionHistory,'before_delete')
@event.listens_for(InquiryHistory,'before_update')
@event.listens_for(InquiryHistory,'before_delete')
def immutable_history(mapper,connection,target):
    raise RuntimeError('Decision and inquiry histories are immutable')
