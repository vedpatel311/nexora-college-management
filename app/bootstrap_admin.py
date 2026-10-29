"""One-time, interactive bootstrap; no default identity/password or credential logs."""
import argparse
import getpass
import sys
from sqlalchemy import select
from .settings import production, validate_production


def create_admin(db, name, email, password):
    from .models import User
    from .security import passwords,validate_new_password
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


def bootstrap_environment(factory):
    """One-time hashed-password bootstrap under a DB lock; never resets accounts."""
    import os
    from .models import User,NumberSequence
    from .security import ensure_row
    from argon2 import extract_parameters,Type
    from email_validator import validate_email
    with factory() as db:
        ensure_row(db,NumberSequence,{'name':'bootstrap_admin','value':0})
        db.scalar(select(NumberSequence).where(NumberSequence.name=='bootstrap_admin').with_for_update())
        # Successful repeat startup ignores even stale/removed bootstrap secrets.
        if db.scalar(select(User.id).where(User.role=='admin')):
            db.rollback();return False
        if db.scalar(select(User.id).limit(1)):
            raise RuntimeError('Initial bootstrap requires an empty user database; existing accounts were preserved')
        if os.getenv('BOOTSTRAP_ADMIN_ENABLED','').lower()!='true':
            raise RuntimeError('Initial hosted admin bootstrap must be explicitly enabled')
        try:
            name=os.environ['BOOTSTRAP_ADMIN_NAME'].strip()
            email=validate_email(os.environ['BOOTSTRAP_ADMIN_EMAIL'],check_deliverability=False).normalized.lower()
            encoded=os.environ['BOOTSTRAP_ADMIN_PASSWORD_HASH']
            p=extract_parameters(encoded)
            if not (2<=len(name)<=120 and p.type==Type.ID and p.version==19 and p.memory_cost>=65536 and p.time_cost>=3 and p.salt_len>=16 and p.hash_len>=32):raise ValueError()
            allowlist={v.strip().lower() for v in os.getenv('EMAIL_RECIPIENT_ALLOWLIST','').split(',')}
            from .mail_service import recipient_policy,config
            if recipient_policy()=='allowlist' and email not in allowlist:raise ValueError()
            if recipient_policy()=='public' and email!=config().admin.lower():raise ValueError()
        except Exception:raise RuntimeError('Initial admin settings require a valid name, allowlisted email and strong Argon2id hash') from None
        user=User(name=name,email=email,password_hash=encoded,role='admin',active=True,account_status='ACTIVE')
        db.add(user);db.flush()
        # Private immutable-by-procedure bootstrap marker, not public site settings.
        db.add(NumberSequence(name='bootstrap_admin_completed',value=user.id))
        db.commit();return True


def main():
    parser = argparse.ArgumentParser(description='Create the first private hosted-test administrator interactively')
    parser.add_argument('--confirm-hosted-test', action='store_true')
    parser.add_argument('--generate-hash',action='store_true',help='Generate an Argon2id hash privately; pipe output to pbcopy')
    args = parser.parse_args()
    if args.generate_hash:
        from .security import passwords,validate_new_password
        if not sys.stdin.isatty():raise SystemExit('Use an interactive terminal for hidden password entry.')
        password=getpass.getpass('New unique admin password (12+ characters, letters and numbers): ')
        confirm=getpass.getpass('Confirm password: ')
        try:validate_new_password(password)
        except ValueError:raise SystemExit('Password does not meet the strength rules.') from None
        if password!=confirm:raise SystemExit('Passwords do not match.')
        print(passwords.hash(password));return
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
        from .database import SessionLocal
        with SessionLocal() as db:
            create_admin(db, name, email, password)
        print('First administrator created. No credentials were printed or written to a file.')
    except Exception:
        raise SystemExit('Bootstrap refused or failed. Check for an existing administrator and validate the entries privately; existing accounts were not changed.') from None


if __name__ == '__main__':
    main()
