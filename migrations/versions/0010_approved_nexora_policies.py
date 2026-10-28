"""Publish only the course policies explicitly adopted by the user for Nexora."""
import json
from pathlib import Path
from alembic import op
import sqlalchemy as sa
revision='0010'
down_revision='0009'

def upgrade():
    content=json.loads((Path(__file__).parents[1]/'data/0010_approved_nexora_policies.json').read_text())
    connection=op.get_bind()
    courses=sa.Table('public_courses',sa.MetaData(),autoload_with=connection)
    for slug,values in content['programmes'].items():
        connection.execute(courses.update().where(courses.c.slug==slug).values(**values))
    # No source prices, intake, fee periods or academic semester allocations are imported.

def downgrade():
    raise RuntimeError('Policy publication history must be preserved; use a reviewed forward change.')
