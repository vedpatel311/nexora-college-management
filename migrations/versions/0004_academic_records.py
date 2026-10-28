"""Add academic records for authorized ERP workflows; no existing data changes."""
from alembic import op
import sqlalchemy as sa
revision = '0004'
down_revision = '0003'

def upgrade():
    op.create_table('lectures',
        sa.Column('id',sa.Integer(),primary_key=True),
        sa.Column('subject_id',sa.Integer(),sa.ForeignKey('subjects.id'),nullable=False),
        sa.Column('faculty_id',sa.Integer(),sa.ForeignKey('users.id'),nullable=False),
        sa.Column('lecture_date',sa.Date(),nullable=False),
        sa.Column('start_time',sa.Time(),nullable=False),
        sa.Column('end_time',sa.Time(),nullable=False),
        sa.Column('room',sa.String(60),nullable=False),
        sa.Column('class_type',sa.String(20),nullable=False),
        sa.Column('created_by',sa.Integer(),sa.ForeignKey('users.id'),nullable=False),
        sa.UniqueConstraint('subject_id','lecture_date','start_time'))
    op.create_table('attendance',
        sa.Column('id',sa.Integer(),primary_key=True),
        sa.Column('lecture_id',sa.Integer(),sa.ForeignKey('lectures.id'),nullable=False),
        sa.Column('student_id',sa.Integer(),sa.ForeignKey('students.id'),nullable=False),
        sa.Column('present',sa.Boolean(),nullable=False),
        sa.Column('marked_by',sa.Integer(),sa.ForeignKey('users.id'),nullable=False),
        sa.Column('marked_at',sa.DateTime(),nullable=False),
        sa.UniqueConstraint('lecture_id','student_id'))
    op.create_table('fee_records',
        sa.Column('id',sa.Integer(),primary_key=True),
        sa.Column('student_id',sa.Integer(),sa.ForeignKey('students.id'),nullable=False),
        sa.Column('description',sa.String(200),nullable=False),
        sa.Column('due_date',sa.Date(),nullable=False),
        sa.Column('amount',sa.Numeric(12,2),nullable=False),
        sa.Column('currency',sa.String(3),nullable=False),
        sa.Column('verified_by',sa.Integer(),sa.ForeignKey('users.id')),
        sa.Column('verified_at',sa.DateTime()),
        sa.Column('verification_note',sa.String(500)),
        sa.Column('created_by',sa.Integer(),sa.ForeignKey('users.id'),nullable=False),
        sa.CheckConstraint('amount >= 0'))
    op.create_table('examinations',
        sa.Column('id',sa.Integer(),primary_key=True),
        sa.Column('title',sa.String(160),nullable=False),
        sa.Column('subject_id',sa.Integer(),sa.ForeignKey('subjects.id'),nullable=False),
        sa.Column('exam_date',sa.Date(),nullable=False),
        sa.Column('start_time',sa.Time(),nullable=False),
        sa.Column('end_time',sa.Time(),nullable=False),
        sa.Column('room',sa.String(60),nullable=False),
        sa.Column('published',sa.Boolean(),nullable=False),
        sa.Column('created_by',sa.Integer(),sa.ForeignKey('users.id'),nullable=False))
    op.create_table('assessments',
        sa.Column('id',sa.Integer(),primary_key=True),
        sa.Column('subject_id',sa.Integer(),sa.ForeignKey('subjects.id'),nullable=False),
        sa.Column('title',sa.String(160),nullable=False),
        sa.Column('maximum',sa.Numeric(8,2),nullable=False),
        sa.Column('pass_mark',sa.Numeric(8,2),nullable=False),
        sa.Column('created_by',sa.Integer(),sa.ForeignKey('users.id'),nullable=False),
        sa.CheckConstraint('maximum > 0'))
    op.create_table('marks',
        sa.Column('id',sa.Integer(),primary_key=True),
        sa.Column('assessment_id',sa.Integer(),sa.ForeignKey('assessments.id'),nullable=False),
        sa.Column('student_id',sa.Integer(),sa.ForeignKey('students.id'),nullable=False),
        sa.Column('score',sa.Numeric(8,2),nullable=False),
        sa.Column('status',sa.String(16),nullable=False),
        sa.Column('entered_by',sa.Integer(),sa.ForeignKey('users.id'),nullable=False),
        sa.Column('submitted_at',sa.DateTime()),
        sa.Column('published_by',sa.Integer(),sa.ForeignKey('users.id')),
        sa.Column('published_at',sa.DateTime()),
        sa.UniqueConstraint('assessment_id','student_id'))
    op.create_table('notices',
        sa.Column('id',sa.Integer(),primary_key=True),
        sa.Column('title',sa.String(160),nullable=False),
        sa.Column('body',sa.Text(),nullable=False),
        sa.Column('audience',sa.String(16),nullable=False),
        sa.Column('programme_id',sa.Integer(),sa.ForeignKey('programmes.id')),
        sa.Column('semester',sa.Integer()),
        sa.Column('published_at',sa.DateTime(),nullable=False),
        sa.Column('published_by',sa.Integer(),sa.ForeignKey('users.id'),nullable=False))

def downgrade():
    raise RuntimeError('Destructive downgrade disabled. Preserve academic records.')
