"""Preserve explicit administrative exam entry authorizations."""
from alembic import op
import sqlalchemy as sa
revision='0006'
down_revision='0005'

def upgrade():
    op.create_table('hall_tickets',
        sa.Column('id',sa.Integer(),primary_key=True),
        sa.Column('student_id',sa.Integer(),sa.ForeignKey('students.id'),nullable=False),
        sa.Column('examination_id',sa.Integer(),sa.ForeignKey('examinations.id'),nullable=False),
        sa.Column('authorized_by',sa.Integer(),sa.ForeignKey('users.id'),nullable=False),
        sa.Column('authorized_at',sa.DateTime(),nullable=False),
        sa.UniqueConstraint('student_id','examination_id'))

def downgrade():
    raise RuntimeError('Destructive downgrade disabled. Preserve authorizations.')
