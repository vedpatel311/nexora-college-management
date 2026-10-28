"""Add admission applications and review/enrollment audit fields."""
from alembic import op
import sqlalchemy as sa
revision = '0002'
down_revision = '0001'

def upgrade():
    op.create_table('admissions',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('reference', sa.String(32), nullable=False, unique=True),
        sa.Column('name', sa.String(120), nullable=False),
        sa.Column('email', sa.String(255), nullable=False, unique=True),
        sa.Column('phone', sa.String(30), nullable=False),
        sa.Column('programme_id', sa.Integer(), sa.ForeignKey('programmes.id'), nullable=False),
        sa.Column('status', sa.String(16), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('reviewed_by', sa.Integer(), sa.ForeignKey('users.id')),
        sa.Column('reviewed_at', sa.DateTime()),
        sa.Column('review_note', sa.String(1000)),
        sa.Column('student_id', sa.Integer(), sa.ForeignKey('students.id'), unique=True),
        sa.Column('enrolled_by', sa.Integer(), sa.ForeignKey('users.id')),
        sa.Column('enrolled_at', sa.DateTime()))

def downgrade():
    raise RuntimeError('Destructive downgrade disabled; admission history must be preserved.')
