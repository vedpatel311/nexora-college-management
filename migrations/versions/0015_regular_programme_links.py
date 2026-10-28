"""Link the four regular routes using semester counts explicitly approved by the user."""
from alembic import op
import sqlalchemy as sa
revision='0015'
down_revision='0014'

def upgrade():
    bind=op.get_bind()
    for slug,code,name,semesters in [('bca','BCA','Bachelor of Computer Applications',6),('mca','MCA','Master of Computer Applications',4),('bsc-it','B.Sc. IT','Bachelor of Science in Information Technology',6),('msc-it','M.Sc. IT','Master of Science in Information Technology',4)]:
        course=bind.execute(sa.text('SELECT id,programme_id FROM public_courses WHERE slug=:s'),{'s':slug}).mappings().first()
        if course is None or course['programme_id'] is not None:continue
        programme=bind.scalar(sa.text('SELECT id FROM programmes WHERE code=:c'),{'c':code})
        if programme is None:
            result=bind.execute(sa.text('INSERT INTO programmes(code,name,semesters) VALUES (:c,:n,:s)'),{'c':code,'n':name,'s':semesters})
            programme=result.lastrowid
        bind.execute(sa.text('UPDATE public_courses SET programme_id=:p WHERE id=:id'),{'p':programme,'id':course['id']})

def downgrade():
    raise RuntimeError('Academic programme records must be preserved.')
