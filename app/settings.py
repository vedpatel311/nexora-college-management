"""Deployment configuration. Errors deliberately omit environment values."""
import os
from urllib.parse import urlsplit
from sqlalchemy.engine import URL, make_url


def production():
    return os.getenv('APP_ENV', 'development').lower() == 'production'


def database_url(environ=None):
    env = os.environ if environ is None else environ
    try:
        if env.get('DATABASE_URL'):
            url = make_url(env['DATABASE_URL'])
            if url.drivername == 'mysql':
                url = url.set(drivername='mysql+pymysql')
        else:
            required = ('MYSQLHOST', 'MYSQLPORT', 'MYSQLUSER', 'MYSQLPASSWORD', 'MYSQLDATABASE')
            if not all(env.get(k) for k in required):
                raise ValueError()
            url = URL.create('mysql+pymysql', username=env['MYSQLUSER'], password=env['MYSQLPASSWORD'],
                             host=env['MYSQLHOST'], port=int(env['MYSQLPORT']), database=env['MYSQLDATABASE'])
        if url.drivername == 'mysql+pymysql':
            url = url.update_query_dict({'charset': 'utf8mb4'})
        return url
    except Exception:
        raise RuntimeError('Invalid database configuration; configure DATABASE_URL or all five MYSQL variables privately.') from None


def trusted_hosts():
    default = '' if production() else 'localhost,127.0.0.1,[::1],testserver'
    return [value.strip() for value in os.getenv('TRUSTED_HOSTS', default).split(',') if value.strip()]


def validate_production():
    if not production():
        return
    problems = []
    url = database_url()
    if url.drivername != 'mysql+pymysql' or not url.host or url.host in ('localhost', '127.0.0.1', '::1'):
        problems.append('Use the separate hosted MySQL service')
    public = urlsplit(os.getenv('PUBLIC_BASE_URL', ''))
    if (public.scheme != 'https' or not public.hostname or public.hostname in ('localhost', '127.0.0.1', '::1')
            or public.username or public.password or public.query or public.fragment or public.path not in ('', '/')):
        problems.append('PUBLIC_BASE_URL must be the HTTPS website origin')
    hosts = trusted_hosts()
    if not hosts or any('*' in h or '/' in h or ':' in h for h in hosts) or public.hostname not in hosts:
        problems.append('TRUSTED_HOSTS must contain exact public hostnames without wildcards or ports')
    if 'healthcheck.railway.app' not in hosts:
        problems.append('Allow the Railway healthcheck hostname')
    if os.getenv('SESSION_SECURE', '').lower() != 'true':
        problems.append('SESSION_SECURE must be true')
    if os.getenv('TRUST_RAILWAY_PROXY', '').lower() != 'true' or not os.getenv('RAILWAY_ENVIRONMENT_ID'):
        problems.append('Enable Railway proxy handling only inside a Railway environment')
    try:
        from cryptography.fernet import Fernet
        Fernet(os.environ['MAIL_ENCRYPTION_KEY'].encode())
    except Exception:
        problems.append('Configure the same valid MAIL_ENCRYPTION_KEY on web and worker')
    mode = os.getenv('EMAIL_MODE', 'capture').lower()
    enabled = os.getenv('EMAIL_ENABLED', 'false').lower() == 'true'
    if mode not in ('capture', 'smtp') or (mode == 'capture' and enabled):
        problems.append('Choose disabled capture or explicitly enabled SMTP')
    if mode == 'capture' and not os.getenv('EMAIL_CAPTURE_DIR', '').startswith('/'):
        problems.append('Capture mode requires an absolute persistent EMAIL_CAPTURE_DIR on the worker')
    if mode == 'smtp' and enabled:
        from .mail_service import config, validate_smtp
        try:
            validate_smtp(config())
        except Exception:
            problems.append('Complete Gmail SMTP configuration is required')
    # The public development site is deliberately limited to approved testers.
    if not os.getenv('EMAIL_RECIPIENT_ALLOWLIST', '').strip():
        problems.append('Set EMAIL_RECIPIENT_ALLOWLIST to approved tester/admin addresses')
    else:
        from email_validator import validate_email
        try:
            for address in os.environ['EMAIL_RECIPIENT_ALLOWLIST'].split(','):
                validate_email(address.strip(), check_deliverability=False)
        except Exception:
            problems.append('EMAIL_RECIPIENT_ALLOWLIST must contain exact valid email addresses')
    try:
        for key, default in [('EMAIL_SENDS_PER_HOUR', 100), ('MAX_REQUEST_BYTES', 65536),
                             ('ACTIVATION_HOURS', 24), ('RESET_MINUTES', 30), ('EMAIL_MAX_ATTEMPTS', 5)]:
            if int(os.getenv(key, str(default))) <= 0:
                raise ValueError()
    except ValueError:
        problems.append('Limits and expiry settings must be positive integers')
    if problems:
        raise RuntimeError('Production configuration blocked: ' + '; '.join(problems))
