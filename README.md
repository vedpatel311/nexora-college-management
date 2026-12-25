# Nexora College Management System

A college website and management portal: prospective students apply online, admins review and enrol them, and students, faculty and admins each get their own portal.

**Live site:** [nexora-college-management.onrender.com](https://nexora-college-management.onrender.com) (the first visit may take about a minute to load)


**Stack:** FastAPI, SQLAlchemy, MySQL 8, and plain HTML/CSS/JavaScript (no frontend build step).

## Features

**Admissions**
1. An applicant picks a programme (BCA, MCA, B.Sc. IT or M.Sc. IT) and applies, receiving a reference number and an email.
2. An admin searches, reviews, and approves or rejects the application.
3. Approval creates the student record and Student ID, and emails a single-use activation link.
4. The student sets a password and signs in with their Student ID or email.

**Also included:** public programme and contact pages, inquiry tracking, admission cycles, email outbox with retries, password reset, student records, subjects, timetable, attendance, marks, exams, hall tickets, fees and notices.

**Not yet built:** SGPA/CGPA, supplementary exams, semester promotion and electives.

## Run locally

Requires Python 3.14 and MySQL 8.

```sh
python3 -m venv .venv
source .venv/bin/activate            # Windows: .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
mysql -u root -p < mysql_setup.sql   # creates the database and the nexora user
mysql -u root -p -e "ALTER USER 'nexora'@'localhost' IDENTIFIED BY 'YOUR_PASSWORD'"
cp .env.example .env                 # then put YOUR_PASSWORD in DATABASE_URL
python -m alembic upgrade head
python -m uvicorn app.main:app --reload --port 8002
```

Open <http://127.0.0.1:8002>. Emailed links use port 8002 by default; set `PUBLIC_BASE_URL` in `.env` if you use another port.

To create demo admin, faculty and student accounts in an **empty** database:

```sh
read -s DEMO_PASSWORD && export DEMO_PASSWORD   # at least 12 characters
python -m app.seed
unset DEMO_PASSWORD
```

They sign in as `admin@nexora.test`, `faculty@nexora.test` and `student@nexora.test`. Never use demo accounts in production.

**Email** is captured to `.local/mail-capture/` by default and nothing is sent. Run `python -m app.email_worker` in a second terminal to process it. To send real email, set the SMTP values and `EMAIL_MODE=smtp` in `.env`.

## Test

```sh
python -m pytest -q
node tests/test_admissions_selection.mjs
node tests/test_contact_form.mjs

# Real-browser checks, using a temporary database and no real email
pip install -r requirements-browser.txt && python -m playwright install chromium
python -m scripts.verify_admissions_browser
python -m scripts.verify_student_browser
```

GitHub Actions runs all of these, plus checks on MySQL, TiDB and the Docker image, on every push.

Keep `.env` private and never commit it.
