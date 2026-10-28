"""Apply the user's explicit per-academic-year basis to the four website fees."""
from alembic import op
import sqlalchemy as sa
revision='0013'
down_revision='0012'

def upgrade():
    courses=sa.table('public_courses',sa.column('slug',sa.String()),sa.column('fee_period',sa.String()),sa.column('fee_is_indicative',sa.Boolean()))
    op.get_bind().execute(courses.update().where(courses.c.slug.in_(['bca','mca','bsc-it','msc-it'])).values(fee_period='Per academic year',fee_is_indicative=False))
    # Website display configuration only: no amount changes or student dues.

def downgrade():
    raise RuntimeError('Use a reviewed forward configuration update instead.')
