"""Add student profile/enrollment metadata and audit history; preserve all identifiers."""
from alembic import op
import sqlalchemy as sa
revision='0016'
down_revision='0015'


def upgrade():
    bind=op.get_bind()
    # Fail before DDL rather than silently correcting an invalid legacy semester.
    if bind.scalar(sa.text('SELECT COUNT(*) FROM students WHERE semester < 1')):
        raise RuntimeError('Student migration requires reviewed legacy semester corrections; no automatic repair performed')
    fields=[sa.Column(name,sa.String(length)) for name,length in {
        'first_name':60,'middle_name':60,'last_name':60,'gender':50,'phone':30,
        'address':500,'city':80,'state':80,'postal_code':20,'emergency_contact_name':120,
        'emergency_contact_number':30,'academic_year':9,'batch':40,'section':40,
        'roll_number':40,'roll_scope_key':64}.items()]
    fields += [sa.Column('date_of_birth',sa.Date),sa.Column('admission_date',sa.Date),
        sa.Column('expected_graduation_year',sa.Integer),
        sa.Column('enrollment_status',sa.String(16),nullable=False,server_default='active'),
        sa.Column('document_status',sa.String(16),nullable=False,server_default='pending'),
        sa.Column('documents_verified_by',sa.Integer),sa.Column('documents_verified_at',sa.DateTime),
        sa.Column('created_at',sa.DateTime),sa.Column('updated_at',sa.DateTime),
        sa.Column('created_by',sa.Integer),sa.Column('updated_by',sa.Integer),
        sa.Column('version',sa.Integer,nullable=False,server_default='1')]
    inspector=sa.inspect(bind)
    columns={c['name'] for c in inspector.get_columns('students')}
    foreign_keys={c['name'] for c in inspector.get_foreign_keys('students')}
    unique={c['name'] for c in inspector.get_unique_constraints('students')}
    checks={c['name'] for c in inspector.get_check_constraints('students')}
    # MySQL uses native ALTER operations; SQLite batch is for isolated tests.
    with op.batch_alter_table('students') as batch:
        for column in fields:
            if column.name not in columns:batch.add_column(column)
        for column in ('documents_verified_by','created_by','updated_by'):
            name='fk_students_'+column
            if name not in foreign_keys:batch.create_foreign_key(name,'users',[column],['id'])
        if 'uq_student_roll_scope' not in unique:batch.create_unique_constraint('uq_student_roll_scope',['roll_scope_key'])
        for name,expression in {
            'ck_student_semester_positive':'semester >= 1',
            'ck_student_enrollment_status':"enrollment_status IN ('pending','active','on_hold','graduated','withdrawn')",
            'ck_student_document_status':"document_status IN ('pending','verified','needs_review')"}.items():
            if name not in checks:batch.create_check_constraint(name,expression)
    indexes={i['name'] for i in sa.inspect(bind).get_indexes('students')}
    for name,columns in [('ix_students_directory',['programme_id','semester','enrollment_status']),('ix_students_batch',['batch'])]:
        if name not in indexes:op.create_index(name,'students',columns)
    if not sa.inspect(bind).has_table('student_history'):
        op.create_table('student_history',sa.Column('id',sa.Integer,primary_key=True),
            sa.Column('student_id',sa.Integer,sa.ForeignKey('students.id')),
            sa.Column('actor_id',sa.Integer,sa.ForeignKey('users.id'),nullable=False),
            sa.Column('action',sa.String(40),nullable=False),sa.Column('changed_fields',sa.JSON,nullable=False),
            sa.Column('reason',sa.String(500)),sa.Column('created_at',sa.DateTime,nullable=False))
        op.create_index('ix_student_history_student_id','student_history',['student_id'])


def downgrade():
    raise RuntimeError('Student profiles and audit history must be preserved; use a reviewed forward repair')
