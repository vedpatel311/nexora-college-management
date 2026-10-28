"""Expand public programme content and preserve course choice before academic setup."""
import json
from pathlib import Path
from alembic import op
import sqlalchemy as sa
revision='0007'
down_revision='0006'

def upgrade():
    for name,type_ in [('introduction',sa.Text()),('degree_level',sa.String(40)),('learning_areas',sa.JSON()),('curriculum',sa.Text()),('practical_opportunities',sa.JSON()),('career_paths',sa.JSON()),('eligibility',sa.Text()),('image_path',sa.String(255)),('image_alt',sa.String(255)),('updated_at',sa.DateTime())]:
        op.add_column('public_courses',sa.Column(name,type_,nullable=True))
    for name in ('curriculum_verified','eligibility_verified'):
        op.add_column('public_courses',sa.Column(name,sa.Boolean(),nullable=False,server_default=sa.false()))
    with op.batch_alter_table('public_courses') as batch:
        batch.add_column(sa.Column('updated_by',sa.Integer(),sa.ForeignKey('users.id',name='fk_public_course_updated_by'),nullable=True))
    with op.batch_alter_table('admissions') as batch:
        batch.alter_column('programme_id',existing_type=sa.Integer(),nullable=True)
        batch.add_column(sa.Column('public_course_id',sa.Integer(),sa.ForeignKey('public_courses.id',name='fk_admission_public_course'),nullable=True))
    connection=op.get_bind()
    courses=sa.Table('public_courses',sa.MetaData(),autoload_with=connection)
    content=json.loads((Path(__file__).parents[1]/'data/0007_course_content.json').read_text())
    for slug,values in content.items():
        overview=values.pop('overview')
        connection.execute(courses.update().where(courses.c.slug==slug).values(**values))
        # Preserve any administrator-written overview instead of overwriting it.
        connection.execute(courses.update().where(courses.c.slug==slug,courses.c.description==(courses.c.name+'. Contact admissions for confirmed curriculum, eligibility and fee information.')).values(description=overview))

def downgrade():
    raise RuntimeError('Destructive downgrade disabled. Preserve content and applications.')
