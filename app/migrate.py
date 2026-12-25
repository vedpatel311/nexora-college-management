"""Explicit migration process; never seeds accounts or reads local database dumps."""
import ssl
from functools import lru_cache
from pathlib import Path
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import text
from .database import engine
from .settings import validate_production


def alembic_config():
    return Config(str(Path(__file__).resolve().parents[1] / 'alembic.ini'))


@lru_cache
def schema_head():
    return ScriptDirectory.from_config(alembic_config()).get_current_head()


def schema_current(db):
    return db.scalar(text('SELECT version_num FROM alembic_version')) == schema_head()


def migration_engine():
    # Schema changes on small hosted databases can outlast the web app's short
    # query timeouts; a timeout midway would leave a partial migration.
    if engine.dialect.name != 'mysql':
        return engine
    from sqlalchemy import create_engine
    from sqlalchemy.pool import NullPool
    from .database import connect_args
    return create_engine(engine.url, poolclass=NullPool, hide_parameters=True,
                         connect_args={**connect_args, 'read_timeout': 180, 'write_timeout': 180})


def uses_tls(connection):
    # Check the client socket: hosted proxies may not report Ssl_cipher.
    socket = getattr(connection.connection.driver_connection, '_sock', None)
    return isinstance(socket, ssl.SSLSocket) and bool(socket.cipher())


def upgrade():
    validate_production()
    import logging
    logger = logging.getLogger('nexora.migrate')
    logger.info('Migration stage: database-connect')
    with migration_engine().connect() as connection:
        mysql = connection.dialect.name == 'mysql'
        acquired = False
        try:
            if mysql:
                from .settings import platform,production
                if production() and platform()=='render':
                    version=connection.scalar(text('SELECT VERSION()'))
                    if not str(version).startswith('8.') or not uses_tls(connection):
                        raise RuntimeError('Hosted startup requires MySQL 8 and negotiated verified TLS')
                    connection.commit()
                acquired = connection.scalar(text("SELECT GET_LOCK('nexora_schema_migration',30)")) == 1
                connection.commit()
                if not acquired:
                    raise RuntimeError('Another migration is running; retry after it finishes')
            logger.info('Migration stage: alembic-upgrade')
            cfg = alembic_config()
            cfg.attributes['connection'] = connection
            command.upgrade(cfg, 'head')
            connection.commit()
        finally:
            if acquired:
                connection.execute(text("SELECT RELEASE_LOCK('nexora_schema_migration')"))
                connection.commit()


def main():
    try:
        upgrade()
        print('Database migrations are at the application head. No account seed or data import was performed.')
    except Exception as exc:
        from .startup_diagnostics import log_failure
        log_failure(exc, 'explicit-database-migrations')
        print('Migration failed; deployment must stop. Inspect schema and migration revision privately; no automatic reset or downgrade was attempted.')
        raise SystemExit(1) from None


if __name__ == '__main__':
    main()
