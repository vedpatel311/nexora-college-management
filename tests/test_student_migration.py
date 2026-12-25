"""Upgrade a populated legacy schema on an isolated file; never import local data."""
from datetime import datetime
from pathlib import Path
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine,text,inspect


def test_populated_legacy_student_upgrade_is_non_destructive_and_repeatable(tmp_path):
    engine=create_engine('sqlite:///'+str(tmp_path/'migration.db'))
    cfg=Config(str(Path('alembic.ini').resolve()))
    with engine.begin() as connection:
        cfg.attributes['connection']=connection
        command.upgrade(cfg,'0015')
        connection.execute(text("INSERT INTO users(id,name,email,password_hash,role,active,account_status,created_at) VALUES (1,'Legacy Full Name','synthetic@example.com','SYNTHETIC_EXISTING_HASH','student',1,'ACTIVE',:now)"),{'now':datetime(2025,5,1)})
        programme_id=connection.scalar(text("SELECT id FROM programmes ORDER BY id LIMIT 1"))
        connection.execute(text("INSERT INTO students(id,user_id,programme_id,enrollment_no,semester) VALUES (1,1,:programme,'EXISTING-ENROLLMENT',1)"),{'programme':programme_id})
        command.upgrade(cfg,'head');command.upgrade(cfg,'head')
        row=connection.execute(text('SELECT * FROM students')).mappings().one()
        assert row['enrollment_no']=='EXISTING-ENROLLMENT' and row['user_id']==1
        assert row['first_name'] is None and row['phone'] is None and row['created_at'] is None
        assert row['version']==1 and row['enrollment_status']=='active' and row['document_status']=='pending'
        assert connection.scalar(text('SELECT password_hash FROM users'))=='SYNTHETIC_EXISTING_HASH'
        assert connection.scalar(text('SELECT COUNT(*) FROM student_history'))==0
        assert connection.scalar(text('SELECT COUNT(*) FROM email_outbox'))==0
        assert connection.scalar(text('SELECT version_num FROM alembic_version'))=='0016'
        assert any('roll_scope_key' in c['column_names'] for c in inspect(connection).get_unique_constraints('students'))
    engine.dispose()
