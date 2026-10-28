"""Persist public contact enquiries without changing existing tables."""
from alembic import op
import sqlalchemy as sa
revision = '0003'
down_revision = '0002'

def upgrade():
    op.create_table('enquiries',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('reference', sa.String(32), nullable=False, unique=True),
        sa.Column('name', sa.String(120), nullable=False),
        sa.Column('email', sa.String(255), nullable=False),
        sa.Column('message', sa.String(3000), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False))

def downgrade():
    raise RuntimeError('Destructive downgrade disabled; preserve enquiry history.')
