"""Explicit web/worker processes; render-web migrates before serving."""
import argparse
import logging
import os
import sys
from .settings import validate_production


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('process', choices=['web', 'render-web','worker', 'check'])
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format='%(levelname)s %(name)s %(message)s')
    stage = 'database-configuration'
    try:
        # Import database to load private .env only for local development.
        from .database import engine
        stage = 'production-validation'
        validate_production()
        if args.process == 'check':
            print('Runtime configuration checks passed; no connection or deployment was made.')
        elif args.process in ('web','render-web'):
            if args.process=='render-web':
                from .settings import production,platform
                if not production() or platform()!='render':raise RuntimeError('Render startup requires validated production settings')
                from .migrate import upgrade
                from .database import SessionLocal
                from .bootstrap_admin import bootstrap_environment
                stage = 'database-migrations'
                upgrade()
                stage = 'admin-bootstrap'
                created=bootstrap_environment(SessionLocal)
                logging.getLogger('nexora.runtime').info('Hosted startup ready; initial_admin_created=%s',created)
            stage = 'web-server'
            import uvicorn
            uvicorn.run('app.main:app', host='0.0.0.0', port=int(os.getenv('PORT', '8000')),
                        workers=1, proxy_headers=False, access_log=False, server_header=False,
                        timeout_graceful_shutdown=30, log_level='info')
        else:
            # Worker never listens publicly. Sanitized exceptions cause Railway
            # to restart it; DB leases recover any interrupted delivery.
            stage = 'email-worker'
            from .email_worker import main as worker_main
            sys.argv = [sys.argv[0], '--poll', '5']
            worker_main()
    except Exception as exc:
        from .startup_diagnostics import log_failure
        log_failure(exc, stage)
        detail=str(exc) if isinstance(exc,RuntimeError) and str(exc).startswith('Production configuration blocked:') else type(exc).__name__
        logging.getLogger('nexora.runtime').error('Process stopped: %s. Check private configuration and service health.', detail)
        raise SystemExit(1) from None


if __name__ == '__main__':
    main()
