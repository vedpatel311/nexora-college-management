"""Add optional verified public fee information without changing existing course data."""
from alembic import op
import sqlalchemy as sa
revision='0008'
down_revision='0007'

def upgrade():
    op.add_column('public_courses',sa.Column('fee_summary',sa.String(160),nullable=True))

def downgrade():
    raise RuntimeError('Destructive downgrade disabled. Preserve configured fees.')
