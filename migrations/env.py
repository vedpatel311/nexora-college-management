from alembic import context
from app.database import engine, Base
from app import models
from contextlib import nullcontext

external_connection=context.config.attributes.get('connection')
with (nullcontext(external_connection) if external_connection is not None else engine.connect()) as connection:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()
