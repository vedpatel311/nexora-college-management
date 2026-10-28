"""Same image, explicit web/worker processes. Does not migrate automatically."""
import argparse
import logging
import os
import sys
from .settings import validate_production


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('process', choices=['web', 'worker', 'check'])
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format='%(levelname)s %(name)s %(message)s')
    try:
        # Import database to load private .env only for local development.
        from .database import engine
        validate_production()
        if args.process == 'check':
            print('Runtime configuration checks passed; no connection or deployment was made.')
        elif args.process == 'web':
            import uvicorn
            uvicorn.run('app.main:app', host='0.0.0.0', port=int(os.getenv('PORT', '8000')),
                        workers=1, proxy_headers=False, access_log=False, server_header=False,
                        timeout_graceful_shutdown=30, log_level='info')
        else:
            # Worker never listens publicly. Sanitized exceptions cause Railway
            # to restart it; DB leases recover any interrupted delivery.
            from .email_worker import main as worker_main
            sys.argv = [sys.argv[0], '--poll', '5']
            worker_main()
    except Exception as exc:
        logging.getLogger('nexora.runtime').error('Process stopped: %s. Check private configuration and service health.', type(exc).__name__)
        raise SystemExit(1) from None


if __name__ == '__main__':
    main()
