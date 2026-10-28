import os
from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from .settings import database_url, production
if not production():
    load_dotenv()
DATABASE_URL = database_url()
engine = create_engine(DATABASE_URL, pool_pre_ping=True, pool_recycle=280, hide_parameters=True,
                       **({'connect_args': {'connect_timeout': 10}} if DATABASE_URL.drivername == 'mysql+pymysql' else {}))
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
    if re.match(r'^\s*(?:UPDATE\s+|DELETE\s+FROM\s+)[`"]?(?:admission_history|inquiry_history)[`"]?\b',statement,re.I):
        raise RuntimeError('History records are append-only')
