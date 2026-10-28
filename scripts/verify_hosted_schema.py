"""Read-only post-migration schema/configuration check. Never seeds users."""
from sqlalchemy import select, func
from app.database import SessionLocal
from app.models import User, PublicCourse, Programme
from app.migrate import schema_current


def main():
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('--require-empty',action='store_true')
    args=parser.parse_args()
    with SessionLocal() as db:
        assert schema_current(db), 'Schema revision differs from application'
        rows = db.execute(select(PublicCourse.slug, Programme.semesters).join(Programme, PublicCourse.programme_id==Programme.id)).all()
        assert dict(rows)=={'bca':6,'mca':4,'bsc-it':6,'msc-it':4}, 'Review regular programme links'
        users=db.scalar(select(func.count()).select_from(User))
        if args.require_empty:assert users==0,'An initial schema check must not contain imported or seeded accounts'
        print('Migration head and four configured regular programmes verified. Existing user count:', users)


if __name__ == '__main__':
    main()
