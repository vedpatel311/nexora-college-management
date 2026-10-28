"""Adopt user-approved indicative tuition and expand contact inquiries; no student dues."""
from alembic import op
import sqlalchemy as sa
revision='0011'
down_revision='0010'

def upgrade():
    op.add_column('public_courses',sa.Column('tuition_amount_inr',sa.Numeric(12,2),nullable=True))
    op.add_column('public_courses',sa.Column('fee_is_indicative',sa.Boolean(),nullable=False,server_default=sa.false()))
    for name,type_ in [('phone',sa.String(30)),('subject',sa.String(160)),('reviewed_at',sa.DateTime()),('review_note',sa.String(1000))]:
        op.add_column('enquiries',sa.Column(name,type_,nullable=True))
    with op.batch_alter_table('enquiries') as batch:
        batch.add_column(sa.Column('reviewed_by',sa.Integer(),sa.ForeignKey('users.id',name='fk_enquiry_reviewer'),nullable=True))
    connection=op.get_bind()
    courses=sa.table('public_courses',sa.column('slug',sa.String()),sa.column('tuition_amount_inr',sa.Numeric(12,2)),sa.column('fee_is_indicative',sa.Boolean()),sa.column('fees_approved',sa.Boolean()),sa.column('fees_approved_at',sa.DateTime()))
    # Approval is for fictional, indicative website amounts only. No billing period
    # is supplied or inferred, and this migration never writes to fee_records.
    for slug,amount in [('bca',80000),('mca',140000),('bsc-it',75000),('msc-it',100000)]:
        connection.execute(courses.update().where(courses.c.slug==slug).values(tuition_amount_inr=amount,fee_is_indicative=True,fees_approved=True,fees_approved_at=sa.func.current_timestamp()))
    settings=sa.table('site_settings',sa.column('key',sa.String()),sa.column('value',sa.String()))
    defaults={'address':'Knowledge Park, Anand, Gujarat, India','email':'admissions@nexora.example','office_hours':'Monday–Saturday, 9 AM–5 PM','contact_note':'Fictional campus address and placeholder email. Submit an inquiry using the form; no email is sent automatically.'}
    for key,value in defaults.items():
        existing=connection.scalar(sa.select(settings.c.value).where(settings.c.key==key))
        if existing is None:connection.execute(settings.insert().values(key=key,value=value))
        elif not existing.strip():connection.execute(settings.update().where(settings.c.key==key).values(value=value))

def downgrade():
    raise RuntimeError('Destructive downgrade disabled. Preserve fees and inquiry history.')
