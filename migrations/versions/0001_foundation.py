"""Adopt/create the frozen Phase 1 schema without deleting existing records."""
from alembic import op
import sqlalchemy as sa
revision='0001'
down_revision=None

def upgrade():
    # Frozen definitions: later model additions must not leak into this baseline.
    m=sa.MetaData()
    sa.Table('users',m,sa.Column('id',sa.Integer,primary_key=True),sa.Column('name',sa.String(120),nullable=False),sa.Column('email',sa.String(255),nullable=False,unique=True,index=True),sa.Column('password_hash',sa.String(255),nullable=False),sa.Column('role',sa.String(16),nullable=False,index=True),sa.Column('active',sa.Boolean,nullable=False),sa.Column('created_at',sa.DateTime,nullable=False))
    sa.Table('programmes',m,sa.Column('id',sa.Integer,primary_key=True),sa.Column('code',sa.String(20),nullable=False,unique=True),sa.Column('name',sa.String(160),nullable=False),sa.Column('semesters',sa.Integer,nullable=False))
    sa.Table('sessions',m,sa.Column('id',sa.Integer,primary_key=True),sa.Column('token_hash',sa.String(64),nullable=False,unique=True,index=True),sa.Column('user_id',sa.Integer,sa.ForeignKey('users.id',ondelete='CASCADE'),nullable=False),sa.Column('csrf_token',sa.String(64),nullable=False),sa.Column('expires_at',sa.DateTime,nullable=False))
    sa.Table('subjects',m,sa.Column('id',sa.Integer,primary_key=True),sa.Column('programme_id',sa.Integer,sa.ForeignKey('programmes.id'),nullable=False),sa.Column('code',sa.String(30),nullable=False,unique=True),sa.Column('name',sa.String(160),nullable=False),sa.Column('semester',sa.Integer,nullable=False))
    sa.Table('students',m,sa.Column('id',sa.Integer,primary_key=True),sa.Column('user_id',sa.Integer,sa.ForeignKey('users.id'),nullable=False,unique=True),sa.Column('programme_id',sa.Integer,sa.ForeignKey('programmes.id'),nullable=False),sa.Column('enrollment_no',sa.String(30),nullable=False,unique=True),sa.Column('semester',sa.Integer,nullable=False))
    sa.Table('faculty_assignments',m,sa.Column('id',sa.Integer,primary_key=True),sa.Column('faculty_id',sa.Integer,sa.ForeignKey('users.id'),nullable=False),sa.Column('subject_id',sa.Integer,sa.ForeignKey('subjects.id'),nullable=False),sa.UniqueConstraint('faculty_id','subject_id'))
    m.create_all(op.get_bind(),checkfirst=True)

def downgrade():
    raise RuntimeError('Destructive downgrade disabled; restore a reviewed backup instead.')
