"""Require independent Nexora fee approval and optional Honours verification."""
from alembic import op
import sqlalchemy as sa
revision='0009'
down_revision='0008'

def upgrade():
    op.add_column('public_courses',sa.Column('fee_period',sa.String(80),nullable=True))
    op.add_column('public_courses',sa.Column('fees_approved',sa.Boolean(),nullable=False,server_default=sa.false()))
    op.add_column('public_courses',sa.Column('fees_approved_at',sa.DateTime(),nullable=True))
    op.add_column('public_courses',sa.Column('honours_route',sa.String(200),nullable=True))
    op.add_column('public_courses',sa.Column('honours_verified',sa.Boolean(),nullable=False,server_default=sa.false()))
    with op.batch_alter_table('public_courses') as batch:
        batch.add_column(sa.Column('fees_approved_by',sa.Integer(),sa.ForeignKey('users.id',name='fk_course_fee_approver'),nullable=True))

def downgrade():
    raise RuntimeError('Destructive downgrade disabled; preserve publication decisions.')
