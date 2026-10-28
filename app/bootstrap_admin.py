"""One-time, interactive bootstrap; no default identity/password or credential logs."""
import argparse
import getpass
import sys
from sqlalchemy import select
from .database import SessionLocal
from .models import User
from .security import passwords, validate_new_password
from .settings import production, validate_production


def create_admin(db, name, email, password):
    from email_validator import validate_email
    email = validate_email(email, check_deliverability=False).normalized.lower()
    validate_new_password(password)
    from .security import next_number
    next_number(db, 'bootstrap_admin')
    if db.scalar(select(User.id).where(User.role == 'admin')):
        raise ValueError('An admin already exists; bootstrap cannot replace it')
    if db.scalar(select(User.id).where(User.email == email)):
        raise ValueError('The requested email already belongs to an account')
    user = User(name=name.strip(), email=email, password_hash=passwords.hash(password), role='admin', active=True, account_status='ACTIVE')
    db.add(user)
    db.commit()


def main():
    parser = argparse.ArgumentParser(description='Create the first private hosted-test administrator interactively')
    parser.add_argument('--confirm-hosted-test', action='store_true')
    args = parser.parse_args()
    if not args.confirm_hosted_test or not production() or not sys.stdin.isatty():
        raise SystemExit('Run interactively inside the hosted test service with --confirm-hosted-test; never pass a password on the command line.')
    validate_production()
    name = input('Administrator display name: ').strip()
    email = input('Private administrator email: ').strip()
    password = getpass.getpass('Unique administrator password (12+ characters, letters and numbers): ')
    confirm = getpass.getpass('Confirm password: ')
    if not 2 <= len(name) <= 120 or password != confirm:
        raise SystemExit('Invalid name or passwords do not match; no account created.')
    try:
        with SessionLocal() as db:
            create_admin(db, name, email, password)
        print('First administrator created. No credentials were printed or written to a file.')
    except Exception:
        raise SystemExit('Bootstrap refused or failed. Check for an existing administrator and validate the entries privately; existing accounts were not changed.') from None


if __name__ == '__main__':
    main()
