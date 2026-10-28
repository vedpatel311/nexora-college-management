"""Print safe local diagnostics; never print connection strings or exception text."""
import sys
from pathlib import Path
from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
import os

def main():
    print('Virtual environment:', sys.prefix != sys.base_prefix)
    print('Private .env exists:', Path('.env').is_file())
    load_dotenv()
    value = os.getenv('DATABASE_URL')
    if not value:
        print('DATABASE_URL missing. Configure it privately in .env.')
        return 1
    try:
        url = make_url(value)
        print('Expected MySQL driver:', url.drivername == 'mysql+pymysql')
        print('Expected database:', url.database == 'nexora_cms')
        print('Expected user:', url.username == 'nexora')
        with create_engine(url).connect() as db:
            db.execute(text('SELECT 1'))
        print('Database connection: OK')
        return 0
    except Exception as exc:
        print('Database connection failed:', type(exc).__name__, '(details suppressed to protect credentials)')
        return 1

if __name__ == '__main__':
    raise SystemExit(main())
