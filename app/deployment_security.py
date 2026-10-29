"""Same-origin protection and privacy-safe operational logs behind Railway TLS."""
import ipaddress
import logging
import os
import secrets
import time
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.responses import JSONResponse
from .settings import production, trusted_hosts,platform

log = logging.getLogger('nexora.requests')


def railway_proxy():
    return platform()=='railway' and os.getenv('TRUST_RAILWAY_PROXY', '').lower() == 'true' and bool(os.getenv('RAILWAY_ENVIRONMENT_ID'))


def client_identity(request):
    if platform()=='render' and os.getenv('RENDER','').lower()=='true':
        # No trusted network defaults. Render's internal proxy layout is not a
        # documented stable allowlist. Unknown peers stay a conservative bucket.
        peer=request.client.host if request.client else 'unknown'
        networks=[ipaddress.ip_network(c.strip()) for c in os.getenv('TRUSTED_PROXY_CIDRS','').split(',') if c.strip()]
        def trusted(value):
            try:return any(ipaddress.ip_address(value) in n for n in networks)
            except ValueError:return False
        if networks and trusted(peer):
            forwarded=','.join(request.headers.getlist('x-forwarded-for')).split(',')
            for value in reversed(forwarded):
                value=value.strip()
                try:ipaddress.ip_address(value)
                except ValueError:return peer
                if not trusted(value):return value
        return peer
    if railway_proxy():
        # Railway's documented edge header. Never trust client-supplied XFF lists.
        try:
            return str(ipaddress.ip_address(request.headers.get('x-real-ip', '')))
        except ValueError:
            from fastapi import HTTPException
            raise HTTPException(503, 'Client proxy configuration unavailable') from None
    return request.client.host if request.client else 'unknown'


class DeploymentSecurity(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        started = time.monotonic()
        request_id = secrets.token_hex(8)
        if railway_proxy() and request.headers.get('x-forwarded-proto') == 'https':
            request.scope['scheme'] = 'https'
        elif platform()=='render' and os.getenv('RENDER','').lower()=='true':
            # Render terminates public HTTPS. Canonical URL comes from verified
            # deployment metadata; never select scheme/host from supplied headers.
            request.scope['scheme']='https'
        try:
            if request.method in ('POST', 'PUT', 'PATCH'):
                limit = int(os.getenv('MAX_REQUEST_BYTES', '65536'))
                parts, size = [], 0
                async for chunk in request.stream():
                    size += len(chunk)
                    if size > limit:
                        response = JSONResponse({'detail': 'Request is too large'}, status_code=413)
                        break
                    parts.append(chunk)
                else:
                    request._body = b''.join(parts)
                    response = await call_next(request)
            else:
                response = await call_next(request)
        except Exception as exc:
            # No body, query string, SQL parameters, mail addresses or tokens.
            log.error('request_failed id=%s category=%s', request_id, type(exc).__name__)
            response = JSONResponse({'detail': 'The request could not be completed', 'request_id': request_id}, status_code=500)
        response.headers['X-Request-ID'] = request_id
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['X-Frame-Options'] = 'DENY'
        response.headers['Referrer-Policy'] = 'no-referrer'
        response.headers['Permissions-Policy'] = 'camera=(), microphone=(), geolocation=()'
        if production() or not request.url.path.startswith(('/docs','/redoc')):
            response.headers['Content-Security-Policy'] = "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; font-src 'self'; object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'"
        if request.url.path.startswith(('/api/', '/portal', '/activate', '/reset-password', '/forgot-password', '/login')):
            response.headers['Cache-Control'] = 'no-store'
        if production():
            response.headers['Strict-Transport-Security'] = 'max-age=31536000'
        route = request.scope.get('route')
        log.info('request id=%s method=%s route=%s status=%d elapsed_ms=%d', request_id, request.method,
                 getattr(route, 'path', 'unmatched'), response.status_code, int((time.monotonic()-started)*1000))
        processor=getattr(request.app.state,'email_processor',None)
        if processor and response.status_code<400 and not request.url.path.startswith(('/assets/','/api/health','/api/admin/email-provider-check')):
            processor.kick()
        return response


def configure_security(app):
    app.add_middleware(DeploymentSecurity)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=trusted_hosts(), www_redirect=False)
