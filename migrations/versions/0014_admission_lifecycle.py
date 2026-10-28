"""Durable admissions, enrollment, secure account tokens, outbox and notification history."""
from alembic import op
import sqlalchemy as sa
revision='0014'
down_revision='0013'

def upgrade():
    bind=op.get_bind()
    def add_column(table,column):
        if column.name not in {c['name'] for c in sa.inspect(bind).get_columns(table)}:op.add_column(table,column)
    def create_table(name,*columns):
        if not sa.inspect(bind).has_table(name):op.create_table(name,*columns)
    def create_index(name,table,columns):
        if name not in {i['name'] for i in sa.inspect(bind).get_indexes(table)}:op.create_index(name,table,columns)
    add_column('users',sa.Column('account_status',sa.String(24),nullable=False,server_default='ACTIVE'))
    add_column('public_courses',sa.Column('accepts_applications',sa.Boolean,nullable=False,server_default=sa.true()))
    create_table('admission_cycles',sa.Column('id',sa.Integer,primary_key=True),sa.Column('code',sa.String(20),unique=True,nullable=False),sa.Column('name',sa.String(120),nullable=False),sa.Column('active',sa.Boolean,nullable=False),sa.Column('opens_at',sa.DateTime),sa.Column('closes_at',sa.DateTime))
    create_table('number_sequences',sa.Column('name',sa.String(80),primary_key=True),sa.Column('value',sa.Integer,nullable=False))
    bind=op.get_bind()
    cycles=sa.table('admission_cycles',sa.column('code'),sa.column('name'),sa.column('active'))
    if not bind.scalar(sa.text("SELECT id FROM admission_cycles WHERE code='2026'")):
        bind.execute(cycles.insert().values(code='2026',name='2026 Admissions',active=True))
    cycle_id=bind.scalar(sa.text("SELECT id FROM admission_cycles WHERE code='2026'"))
    columns={c['name'] for c in sa.inspect(bind).get_columns('admissions')}
    constraints=sa.inspect(bind).get_unique_constraints('admissions')
    names={c['name'] for c in constraints}
    with op.batch_alter_table('admissions',naming_convention={'uq':'uq_%(table_name)s_%(column_0_name)s'}) as batch:
        for constraint in constraints:
            if constraint['column_names']==['email']:batch.drop_constraint(constraint['name'] or 'uq_admissions_email',type_='unique')
        if 'cycle_id' not in columns:batch.add_column(sa.Column('cycle_id',sa.Integer,sa.ForeignKey('admission_cycles.id',name='fk_admission_cycle')))
        if 'submission_key' not in columns:batch.add_column(sa.Column('submission_key',sa.String(64)))
        if 'request_fingerprint' not in columns:batch.add_column(sa.Column('request_fingerprint',sa.String(64)))
        if 'uq_admission_submission_key' not in names:batch.create_unique_constraint('uq_admission_submission_key',['submission_key'])
        if 'uq_admission_email_cycle' not in names:batch.create_unique_constraint('uq_admission_email_cycle',['email','cycle_id'])
    create_index('ix_admissions_email','admissions',['email'])
    create_table('admission_history',sa.Column('id',sa.Integer,primary_key=True),sa.Column('admission_id',sa.Integer,sa.ForeignKey('admissions.id'),nullable=False,index=True),sa.Column('reference',sa.String(32),nullable=False),sa.Column('previous_status',sa.String(16)),sa.Column('new_status',sa.String(16),nullable=False),sa.Column('admin_id',sa.Integer,sa.ForeignKey('users.id')),sa.Column('reason',sa.String(1000)),sa.Column('applicant_message',sa.String(1000)),sa.Column('created_at',sa.DateTime,nullable=False))
    create_table('enrollments',sa.Column('id',sa.Integer,primary_key=True),sa.Column('admission_id',sa.Integer,sa.ForeignKey('admissions.id'),nullable=False,unique=True),sa.Column('student_id',sa.Integer,sa.ForeignKey('students.id'),nullable=False),sa.Column('programme_id',sa.Integer,sa.ForeignKey('programmes.id'),nullable=False),sa.Column('cycle_id',sa.Integer,sa.ForeignKey('admission_cycles.id'),nullable=False),sa.Column('enrolled_by',sa.Integer,sa.ForeignKey('users.id')),sa.Column('created_at',sa.DateTime,nullable=False),sa.UniqueConstraint('student_id','cycle_id'))
    create_table('account_tokens',sa.Column('id',sa.Integer,primary_key=True),sa.Column('user_id',sa.Integer,sa.ForeignKey('users.id'),nullable=False,index=True),sa.Column('purpose',sa.String(16),nullable=False),sa.Column('token_hash',sa.String(64),nullable=False,unique=True),sa.Column('expires_at',sa.DateTime,nullable=False,index=True),sa.Column('used_at',sa.DateTime),sa.Column('created_at',sa.DateTime,nullable=False))
    create_table('email_outbox',sa.Column('id',sa.Integer,primary_key=True),sa.Column('event_key',sa.String(160),nullable=False,unique=True),sa.Column('recipient',sa.String(255),nullable=False),sa.Column('template',sa.String(40),nullable=False),sa.Column('encrypted_payload',sa.Text,nullable=False),sa.Column('status',sa.String(16),nullable=False,index=True),sa.Column('attempts',sa.Integer,nullable=False),sa.Column('retry_limit',sa.Integer,nullable=False),sa.Column('available_at',sa.DateTime,nullable=False,index=True),sa.Column('locked_at',sa.DateTime),sa.Column('claim_id',sa.String(64)),sa.Column('sent_at',sa.DateTime),sa.Column('last_error',sa.String(160)),sa.Column('delivery_mode',sa.String(16)),sa.Column('created_at',sa.DateTime,nullable=False))
    create_table('admin_notifications',sa.Column('id',sa.Integer,primary_key=True),sa.Column('event_key',sa.String(160),nullable=False,unique=True),sa.Column('kind',sa.String(24),nullable=False),sa.Column('record_id',sa.Integer,nullable=False),sa.Column('title',sa.String(160),nullable=False),sa.Column('created_at',sa.DateTime,nullable=False),sa.Column('read_by',sa.Integer,sa.ForeignKey('users.id')),sa.Column('read_at',sa.DateTime))
    columns={c['name'] for c in sa.inspect(bind).get_columns('enquiries')}
    names={c['name'] for c in sa.inspect(bind).get_unique_constraints('enquiries')}
    with op.batch_alter_table('enquiries') as batch:
        if 'status' not in columns:batch.add_column(sa.Column('status',sa.String(16),nullable=False,server_default='open'))
        if 'submission_key' not in columns:batch.add_column(sa.Column('submission_key',sa.String(64)))
        if 'uq_enquiry_submission_key' not in names:batch.create_unique_constraint('uq_enquiry_submission_key',['submission_key'])
        if 'request_fingerprint' not in columns:batch.add_column(sa.Column('request_fingerprint',sa.String(64)))
    create_table('inquiry_history',sa.Column('id',sa.Integer,primary_key=True),sa.Column('enquiry_id',sa.Integer,sa.ForeignKey('enquiries.id'),nullable=False,index=True),sa.Column('previous_status',sa.String(16)),sa.Column('new_status',sa.String(16),nullable=False),sa.Column('admin_id',sa.Integer,sa.ForeignKey('users.id')),sa.Column('note',sa.String(1000)),sa.Column('created_at',sa.DateTime,nullable=False))
    create_table('rate_buckets',sa.Column('key',sa.String(64),primary_key=True),sa.Column('count',sa.Integer,nullable=False),sa.Column('expires_at',sa.DateTime,nullable=False,index=True))
    # Backfill only legacy applications. Keep reference, original status in history,
    # student IDs, passwords and all academic/payment data intact.
    rows=bind.execute(sa.text('SELECT * FROM admissions')).mappings().all()
    for row in rows:
        if bind.scalar(sa.text('SELECT id FROM admission_history WHERE admission_id=:id'),{'id':row['id']}):continue
        bind.execute(sa.text('UPDATE admissions SET cycle_id=:c WHERE id=:id'),{'c':cycle_id,'id':row['id']})
        new='approved' if row['status']=='enrolled' else row['status'].lower()
        bind.execute(sa.text('INSERT INTO admission_history (admission_id,reference,previous_status,new_status,admin_id,reason,created_at) VALUES (:id,:ref,:old,:new,:admin,:reason,:created)'),{'id':row['id'],'ref':row['reference'],'old':row['status'],'new':new,'admin':row['reviewed_by'],'reason':'Legacy admission imported; original status retained.','created':row['reviewed_at'] or row['created_at']})
        if new!=row['status']:bind.execute(sa.text('UPDATE admissions SET status=:s WHERE id=:id'),{'s':new,'id':row['id']})
        if row['student_id'] is not None and row['programme_id'] is not None:
            bind.execute(sa.text('INSERT INTO enrollments(admission_id,student_id,programme_id,cycle_id,enrolled_by,created_at) VALUES (:a,:s,:p,:c,:u,:t)'),{'a':row['id'],'s':row['student_id'],'p':row['programme_id'],'c':cycle_id,'u':row['enrolled_by'],'t':row['enrolled_at'] or row['created_at']})
    bind.execute(sa.text("UPDATE enquiries SET status='resolved' WHERE reviewed_at IS NOT NULL AND NOT EXISTS (SELECT 1 FROM inquiry_history WHERE enquiry_id=enquiries.id)"))
    for row in bind.execute(sa.text('SELECT id,status,reviewed_by,reviewed_at,review_note,created_at FROM enquiries')).mappings():
        if bind.scalar(sa.text('SELECT id FROM inquiry_history WHERE enquiry_id=:id'),{'id':row['id']}):continue
        bind.execute(sa.text('INSERT INTO inquiry_history(enquiry_id,previous_status,new_status,admin_id,note,created_at) VALUES (:id,NULL,:s,:u,:n,:t)'),{'id':row['id'],'s':row['status'],'u':row['reviewed_by'],'n':row['review_note'] or 'Legacy inquiry imported','t':row['reviewed_at'] or row['created_at']})
    # Database trigger installation is a separate optional DBA task. App-level
    # append-only guards require no global privilege or binary-log setting changes.

def downgrade():
    raise RuntimeError('Destructive downgrade disabled. Preserve admissions and email audit history.')
