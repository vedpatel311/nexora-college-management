"""Explicit field allowlists. Enrollment identifiers and registered emails are read-only."""
from datetime import date,datetime
from typing import Literal
from pydantic import BaseModel,ConfigDict,Field,field_validator,model_validator
from .security import normalize_phone

EnrollmentState=Literal['pending','active','on_hold','graduated','withdrawn']
DocumentState=Literal['pending','verified','needs_review']

class StrictBody(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
    @model_validator(mode='before')
    @classmethod
    def blank_optional(cls,value):
        if isinstance(value,dict):
            return {k:(None if isinstance(v,str) and not v.strip() and k not in ('reason','name') else v) for k,v in value.items()}
        return value

class ContactUpdate(StrictBody):
    expected_version:int=Field(ge=1)
    phone:str|None=Field(default=None,max_length=30)
    address:str|None=Field(default=None,max_length=500)
    city:str|None=Field(default=None,max_length=80)
    state:str|None=Field(default=None,max_length=80)
    postal_code:str|None=Field(default=None,max_length=20,pattern=r'^[A-Za-z0-9 -]+$')
    emergency_contact_name:str|None=Field(default=None,max_length=120)
    emergency_contact_number:str|None=Field(default=None,max_length=30)
    @field_validator('phone','emergency_contact_number')
    @classmethod
    def phone_number(cls,value):return normalize_phone(value) if value else None

class AdminProfileUpdate(ContactUpdate):
    reason:str=Field(min_length=5,max_length=500)
    name:str|None=Field(default=None,min_length=2,max_length=120)
    first_name:str|None=Field(default=None,max_length=60)
    middle_name:str|None=Field(default=None,max_length=60)
    last_name:str|None=Field(default=None,max_length=60)
    date_of_birth:date|None=None
    gender:str|None=Field(default=None,max_length=50)
    @field_validator('date_of_birth')
    @classmethod
    def birth_date(cls,value):
        if value and value>date.today():raise ValueError('Date of birth cannot be in the future')
        return value

class VersionedReason(StrictBody):
    expected_version:int=Field(ge=1)
    reason:str=Field(min_length=5,max_length=500)

class EnrollmentUpdate(VersionedReason):
    programme_id:int|None=Field(default=None,gt=0)
    semester:int|None=Field(default=None,ge=1,le=100)
    academic_year:str|None=Field(default=None,pattern=r'^\d{4}-\d{4}$')
    batch:str|None=Field(default=None,max_length=40)
    roll_number:str|None=Field(default=None,max_length=40)
    section:str|None=Field(default=None,max_length=40)
    admission_date:date|None=None
    expected_graduation_year:int|None=Field(default=None,ge=1900,le=2300)
    @field_validator('programme_id','semester')
    @classmethod
    def required_if_supplied(cls,value):
        if value is None:raise ValueError('Programme and semester cannot be cleared')
        return value
    @field_validator('academic_year')
    @classmethod
    def consecutive_year(cls,value):
        if value and int(value[5:])!=int(value[:4])+1:raise ValueError('Use consecutive years, for example 2026-2027')
        return value
    @field_validator('admission_date')
    @classmethod
    def admission_not_future(cls,value):
        if value and value>date.today():raise ValueError('Admission date cannot be in the future')
        return value

class StatusUpdate(VersionedReason):
    status:EnrollmentState
    confirm:Literal[True]

class DocumentUpdate(VersionedReason):
    status:DocumentState

class StudentSummary(BaseModel):
    id:int
    name:str
    email:str
    enrollment_no:str
    programme_id:int
    programme:str
    programme_code:str
    semester:int
    batch:str|None
    academic_year:str|None
    section:str|None
    roll_number:str|None
    enrollment_status:EnrollmentState
    document_status:DocumentState
    account_status:str
    version:int
    profile_completeness:int
    created_at:datetime|None
    updated_at:datetime|None

class AdmissionLink(BaseModel):
    id:int
    reference:str
    status:str
    submitted_at:datetime
    enrolled_at:datetime|None

class StudentProfile(StudentSummary):
    user_id:int
    first_name:str|None
    middle_name:str|None
    last_name:str|None
    date_of_birth:date|None
    gender:str|None
    phone:str|None
    address:str|None
    city:str|None
    state:str|None
    postal_code:str|None
    emergency_contact_name:str|None
    emergency_contact_number:str|None
    admission_date:date|None
    expected_graduation_year:int|None
    documents_verified_by:int|None
    documents_verified_at:datetime|None
    created_by:int|None
    updated_by:int|None
    admission:AdmissionLink|None
    allowed_semesters:list[int]
    completion_missing:list[str]

class StudentPage(BaseModel):
    items:list[StudentSummary]
    total:int
    page:int
    per_page:int

class FacultyStudent(BaseModel):
    id:int
    name:str
    enrollment_no:str
    programme_id:int
    programme:str
    semester:int
    roll_number:str|None
    section:str|None
    batch:str|None
    academic_year:str|None
    enrollment_status:EnrollmentState

class FacultyPage(BaseModel):
    items:list[FacultyStudent]
    total:int
    page:int
    per_page:int

class AuditEntry(BaseModel):
    id:int
    actor_id:int
    action:str
    changed_fields:list[str]
    reason:str|None
    created_at:datetime

class CountGroup(BaseModel):
    key:str
    count:int

class StudentStatistics(BaseModel):
    total:int
    active:int
    pending_documents:int
    inactive_or_graduated:int
    by_course:list[CountGroup]
    by_semester:list[CountGroup]
    by_status:list[CountGroup]
