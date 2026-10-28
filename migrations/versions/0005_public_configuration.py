"""Store the four user-requested public courses and configurable contact details."""
from alembic import op
import sqlalchemy as sa
revision='0005'
down_revision='0004'

def upgrade():
    op.create_table('public_courses',
        sa.Column('id',sa.Integer(),primary_key=True),
        sa.Column('slug',sa.String(20),nullable=False,unique=True),
        sa.Column('code',sa.String(20),nullable=False,unique=True),
        sa.Column('name',sa.String(160),nullable=False),
        sa.Column('description',sa.Text(),nullable=False),
        sa.Column('duration',sa.String(80)),
        sa.Column('programme_id',sa.Integer(),sa.ForeignKey('programmes.id'),unique=True))
    op.create_table('site_settings',sa.Column('key',sa.String(40),primary_key=True),sa.Column('value',sa.String(1000),nullable=False))
    # Names are explicitly requested by the user. No invented eligibility, fees or duration.
    catalogue=sa.table('public_courses',sa.column('slug'),sa.column('code'),sa.column('name'),sa.column('description'),sa.column('programme_id'))
    programmes=sa.table('programmes',sa.column('id'),sa.column('code'))
    connection=op.get_bind()
    for slug,code,name in [('bca','BCA','Bachelor of Computer Applications'),('mca','MCA','Master of Computer Applications'),('bsc-it','B.Sc. IT','Bachelor of Science in Information Technology'),('msc-it','M.Sc. IT','Master of Science in Information Technology')]:
        programme_id=connection.scalar(sa.select(programmes.c.id).where(programmes.c.code==code))
        connection.execute(catalogue.insert().values(slug=slug,code=code,name=name,description=name+'. Contact admissions for confirmed curriculum, eligibility and fee information.',programme_id=programme_id))

def downgrade():
    raise RuntimeError('Destructive downgrade disabled. Preserve public configuration.')
