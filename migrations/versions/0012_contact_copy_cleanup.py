"""Apply the user's Bharuch address and remove the public explanatory contact note."""
from alembic import op
import sqlalchemy as sa
revision='0012'
down_revision='0011'

def upgrade():
    connection=op.get_bind()
    settings=sa.table('site_settings',sa.column('key',sa.String()),sa.column('value',sa.String()))
    for key,value in {'address':'Knowledge Park, Bharuch, Gujarat, India','contact_note':''}.items():
        exists=connection.scalar(sa.select(settings.c.key).where(settings.c.key==key))
        if exists is None:connection.execute(settings.insert().values(key=key,value=value))
        else:connection.execute(settings.update().where(settings.c.key==key).values(value=value))

def downgrade():
    raise RuntimeError('Use a reviewed forward configuration update instead.')
