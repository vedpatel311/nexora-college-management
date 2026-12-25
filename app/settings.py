"""Deployment configuration. Errors deliberately omit environment values."""
import os
from urllib.parse import urlsplit
from sqlalchemy.engine import URL, make_url


def production():
    return os.getenv('APP_ENV', 'development').lower() == 'production'


def platform():
    explicit=os.getenv('DEPLOYMENT_PLATFORM','').lower()
    if explicit:return explicit
    if os.getenv('RENDER','').lower()=='true':return 'render'
    if os.getenv('RAILWAY_ENVIRONMENT_ID'):return 'railway'
    return 'local'


def public_url():
    return (os.getenv('PUBLIC_BASE_URL') or (os.getenv('RENDER_EXTERNAL_URL') if platform()=='render' else None) or 'http://127.0.0.1:8002').rstrip('/')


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
    if production() and platform()=='render':default=os.getenv('RENDER_EXTERNAL_HOSTNAME','')
    return [value.strip() for value in os.getenv('TRUSTED_HOSTS', default).split(',') if value.strip()]


def validate_production():
    if not production():
        return
    problems = []
    url = database_url()
    if url.drivername != 'mysql+pymysql' or not url.host or url.host in ('localhost', '127.0.0.1', '::1'):
        problems.append('Use the separate hosted MySQL service')
    public = urlsplit(public_url())
    if (public.scheme != 'https' or not public.hostname or public.hostname in ('localhost', '127.0.0.1', '::1')
            or public.username or public.password or public.query or public.fragment or public.path not in ('', '/')):
        problems.append('PUBLIC_BASE_URL must be the HTTPS website origin')
    hosts = trusted_hosts()
    if not hosts or any('*' in h or '/' in h or ':' in h for h in hosts) or public.hostname not in hosts:
        problems.append('TRUSTED_HOSTS must contain exact public hostnames without wildcards or ports')
    if os.getenv('SESSION_SECURE', '').lower() != 'true':
        problems.append('SESSION_SECURE must be true')
    if platform()=='railway':
        if 'healthcheck.railway.app' not in hosts:problems.append('Allow the Railway healthcheck hostname')
        if os.getenv('TRUST_RAILWAY_PROXY','').lower()!='true' or not os.getenv('RAILWAY_ENVIRONMENT_ID'):
            problems.append('Enable Railway proxy handling only inside a Railway environment')
    elif platform()=='render':
        external=os.getenv('RENDER_EXTERNAL_HOSTNAME','')
        if (os.getenv('RENDER','').lower()!='true' or not os.getenv('RENDER_SERVICE_ID')
                or not external.endswith('.onrender.com') or external not in hosts):
            problems.append('Render metadata and exact external hostname are required')
        if public.hostname!=external and public.hostname not in hosts:problems.append('Allow the canonical Render hostname')
        if not os.getenv('DATABASE_URL') or not (url.host or '').endswith(('.tidbcloud.com','.aivencloud.com')):
            problems.append('Render test deployment requires a separate hosted TiDB Cloud or Aiven DATABASE_URL')
        try:
            from .tls import mysql_connect_args
            mysql_connect_args(url,require_tls=True)
        except Exception:problems.append('The hosted database requires a valid CA and verified TLS/hostname configuration')
        try:
            import ipaddress
            for cidr in os.getenv('TRUSTED_PROXY_CIDRS','').split(','):
                if cidr.strip():
                    network=ipaddress.ip_network(cidr.strip())
                    if network.prefixlen==0:raise ValueError()
        except ValueError:problems.append('TRUSTED_PROXY_CIDRS must contain specific operator-verified proxy networks')
    else:problems.append('Production requires a supported deployment platform and metadata')
    try:
        from cryptography.fernet import Fernet
        Fernet(os.environ['MAIL_ENCRYPTION_KEY'].encode())
    except Exception:
        problems.append('Configure the same valid MAIL_ENCRYPTION_KEY on web and worker')
    mode = os.getenv('EMAIL_MODE', 'capture').lower()
    enabled = os.getenv('EMAIL_ENABLED', 'false').lower() == 'true'
    if mode not in ('capture', 'smtp','brevo') or (mode == 'capture' and enabled):
        problems.append('Choose disabled capture, SMTP or Brevo HTTPS delivery')
    if mode == 'capture' and not os.getenv('EMAIL_CAPTURE_DIR', '').startswith('/'):
        problems.append('Capture mode requires an absolute persistent EMAIL_CAPTURE_DIR on the worker')
    if mode == 'smtp' and enabled:
        from .mail_service import config, validate_smtp
        try:
            validate_smtp(config())
        except Exception:
            problems.append('Complete Gmail SMTP configuration is required')
    if platform()=='render' and mode!='brevo':problems.append('Render Free requires Brevo HTTPS mode, not SMTP or ephemeral capture')
    if mode=='brevo':
        try:
            from .mail_service import validate_brevo,config
            validate_brevo(config(),require_enabled=False)
        except Exception:problems.append('Configure Brevo API key and verified sender/admin addresses')
    processing=os.getenv('EMAIL_PROCESSING','opportunistic' if platform()=='render' else 'worker')
    if processing not in ('worker','opportunistic','manual'):problems.append('Invalid EMAIL_PROCESSING strategy')
    if platform()=='render' and processing!='opportunistic':problems.append('Render Free uses opportunistic email processing')
    policy=os.getenv('EMAIL_RECIPIENT_POLICY','allowlist').lower()
    if policy not in ('allowlist','public'):problems.append('Invalid EMAIL_RECIPIENT_POLICY')
    if policy=='allowlist' and not os.getenv('EMAIL_RECIPIENT_ALLOWLIST', '').strip():
        problems.append('Set EMAIL_RECIPIENT_ALLOWLIST to approved tester/admin addresses')
    elif os.getenv('EMAIL_RECIPIENT_ALLOWLIST','').strip():
        from email_validator import validate_email
        try:
            for address in os.environ['EMAIL_RECIPIENT_ALLOWLIST'].split(','):
                validate_email(address.strip(), check_deliverability=False)
        except Exception:
            problems.append('EMAIL_RECIPIENT_ALLOWLIST must contain exact valid email addresses')
    try:
        for key, default in [('EMAIL_SENDS_PER_HOUR', 100), ('MAX_REQUEST_BYTES', 65536),
                             ('ACTIVATION_HOURS', 24), ('RESET_MINUTES', 30), ('EMAIL_MAX_ATTEMPTS', 5),
                             ('EMAIL_SENDS_PER_DAY',250),('EMAIL_DRAIN_MAX_JOBS',2),('EMAIL_DRAIN_BUDGET_SECONDS',8),
                             ('EMAIL_DRAIN_INTERVAL_SECONDS',15),('WEB_THREAD_TOKENS',4)]:
            if int(os.getenv(key, str(default))) <= 0:
                raise ValueError()
        if platform()=='render' and (int(os.getenv('EMAIL_DRAIN_MAX_JOBS','2'))>5 or int(os.getenv('EMAIL_DRAIN_BUDGET_SECONDS','8'))>15
                                    or int(os.getenv('WEB_THREAD_TOKENS','4'))>4):raise ValueError()
    except ValueError:
        problems.append('Limits and expiry settings must be positive integers')
    if problems:
        raise RuntimeError('Production configuration blocked: ' + '; '.join(problems))
