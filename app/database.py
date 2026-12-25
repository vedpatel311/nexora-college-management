import os
from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from .settings import database_url, production,platform
if not production():
    load_dotenv()
DATABASE_URL = database_url()
from .tls import mysql_connect_args
connect_args=mysql_connect_args(DATABASE_URL,require_tls=production() and platform()=='render')
engine_url=DATABASE_URL.difference_update_query(['ssl_ca','ssl_verify_cert','ssl_verify_identity']) if 'ssl' in connect_args else DATABASE_URL
engine = create_engine(engine_url, pool_pre_ping=True, pool_recycle=280, hide_parameters=True,connect_args=connect_args,
                       **({'pool_size':3,'max_overflow':2,'pool_timeout':5} if DATABASE_URL.drivername=='mysql+pymysql' else {}))
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
class Base(DeclarativeBase):
    pass
def get_db():
    with SessionLocal() as db:
        yield db

# History is append-only through both ORM and application-issued SQL. Optional
# server-side triggers can additionally be installed by a DBA without granting
# the application SUPER privileges or weakening MySQL binary-log protections.
import re
from sqlalchemy import event
from sqlalchemy.engine import Engine
@event.listens_for(Engine,'before_cursor_execute')
def protect_history_sql(connection,cursor,statement,parameters,context,executemany):
    if re.match(r'^\s*(?:UPDATE\s+|DELETE\s+FROM\s+)[`"]?(?:admission_history|inquiry_history|student_history)[`"]?\b',statement,re.I):
        raise RuntimeError('History records are append-only')
