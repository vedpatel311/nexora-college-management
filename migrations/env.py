from alembic import context
from app.database import engine, Base
from app import models
from contextlib import nullcontext
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.schema import CreateTable

@compiles(CreateTable,'mysql')
def ordered_ids(element,compiler,**kwargs):
    """History and queues sort by id. TiDB otherwise hands each node its own id
    range, breaking that order. MySQL treats this as an ordinary comment."""
    return compiler.visit_create_table(element,**kwargs).rstrip()+' /*T![auto_id_cache] AUTO_ID_CACHE=1 */'

external_connection=context.config.attributes.get('connection')
with (nullcontext(external_connection) if external_connection is not None else engine.connect()) as connection:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()
