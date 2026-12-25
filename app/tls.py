"""MySQL TLS configuration; never fall back to unverified encryption."""
import os
import ssl


def is_tidb_cloud(url):
    return (url.host or '').endswith('.tidbcloud.com')


def mysql_connect_args(url,require_tls=False,environ=None):
    env=os.environ if environ is None else environ
    if url.drivername!='mysql+pymysql':
        if require_tls:raise RuntimeError('Verified MySQL TLS required')
        return {}
    args={'connect_timeout':5,'read_timeout':5,'write_timeout':5}
    ca=env.get('MYSQL_SSL_CA') or url.query.get('ssl_ca')
    pem=env.get('MYSQL_SSL_CA_PEM')
    if is_tidb_cloud(url):
        # TiDB Cloud uses a publicly trusted certificate, so no CA is configured.
        # A leftover CA from an earlier provider must not break verification.
        import certifi
        ca,pem,require_tls=certifi.where(),None,True
        env={key:value for key,value in env.items() if key!='MYSQL_SSL_CA'}
    if ca or pem or require_tls:
        if not ca and not pem:raise RuntimeError('Verified MySQL CA certificate required')
        if ca and pem:raise RuntimeError('Choose one MySQL CA source, file or PEM')
        if env.get('MYSQL_SSL_CA') and url.query.get('ssl_ca') and env['MYSQL_SSL_CA']!=url.query['ssl_ca']:
            raise RuntimeError('Conflicting MySQL CA paths')
        for key in ('ssl_verify_cert','ssl_verify_identity'):
            if key in url.query and str(url.query[key]).lower() not in ('1','true'):
                raise RuntimeError('Disabling MySQL certificate/hostname verification is forbidden')
        if any(k in url.query for k in ('ssl_disabled','ssl_check_hostname','ssl_verify_mode')):
            raise RuntimeError('Unsupported MySQL TLS override')
        try:context=ssl.create_default_context(cafile=str(ca) if ca else None,cadata=pem if pem else None)
        except Exception:raise RuntimeError('MySQL CA file cannot be loaded') from None
        context.minimum_version=ssl.TLSVersion.TLSv1_2
        context.verify_mode=ssl.CERT_REQUIRED;context.check_hostname=True
        args['ssl']=context
    return args
