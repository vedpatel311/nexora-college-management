# Nexora hosted test website: audit and Railway runbook

Prepared 28 October 2026. **Railway preparation only: no Railway project, hosted database, domain or deployment has been created or changed. Local `.env`, credentials and MySQL records were not copied or replaced.** The user subsequently created the private GitHub repository, and the audited first push to `main` is complete: [repository](https://github.com/vedpatel311/nexora-college-management). The [initial CI run](https://github.com/vedpatel311/nexora-college-management/actions/runs/40736165405) passed all checks, including Linux image build/HTTP smoke tests and fresh/repeated MySQL 8.4 upgrades. Earlier statements about Git/CI not yet being initialized are historical audit findings, superseded by this update. Railway setup remains pending.

## Audit and blockers

| Area | Finding and preparation |
| --- | --- |
| Entry point | `app.main:app`, previously a local Uvicorn command. `python -m app.runtime web` now binds `0.0.0.0:$PORT`, one process, no reload, no access logs and graceful shutdown. |
| Frontend | Already served with FastAPI: `/assets/*`, public pages, `/portal/*`, `/api/*`. Retained one public HTTPS origin; no separate static hosting or CORS wildcard needed. |
| Database | Existing MySQL 8 / PyMySQL / Alembic head 0015. Added component-variable support with SQLAlchemy URL encoding; `mysql://` URLs normalize to PyMySQL. SQL parameters are hidden in errors. |
| Migrations | Existing non-destructive migration chain retained. Added explicit `python -m app.migrate` with a MySQL advisory lock and failure exit. No startup seed/reset; no new schema migration in this task. |
| Authentication | Existing Argon2id, HttpOnly/Lax cookies, server role/ownership checks and CSRF retained. Production requires Secure cookies, HTTPS canonical origin and exact trusted hosts. |
| Proxy/security | Railway-specific X-Real-IP handling is explicitly enabled only within Railway. X-Forwarded-For is ignored. Added body limit, no-store private responses, CSP/security headers and sanitized request-ID logs. |
| Mail | Existing encrypted DB outbox/retries retained. Both services must share one **new hosted** encryption key. Added exact tester-recipient allowlist and shared hourly SMTP budget. |
| Accounts/data | Local demo seed is now refused in production. Added interactive first-admin bootstrap with no default identity/password; friends use individual student activation passwords or privately created faculty accounts. |
| Git/build | Folder currently has no `.git` metadata. Expanded ignore rules and Docker allowlist; locked currently tested dependencies; Docker image runs non-root by default. |
| CI/releases | GitHub Actions runs tests, JS checks, fresh/repeated MySQL 8.4 upgrades and a Docker build. No Railway credentials or deployment job. Live deployments must remain manual. |

**Blockers before the website can be shared:**

1. **Gmail SMTP requires Railway Pro or higher.** Free/Trial/Hobby block outbound SMTP. Local Gmail authentication has passed, but that does not prove Railway connectivity. Choose an eligible plan yourself, or separately approve an HTTPS email provider integration; this task did not switch providers or accounts. [Railway outbound email policy](https://docs.railway.com/networking/outbound-networking).
2. **CI build gate resolved:** the Docker daemon remains unavailable on this Mac, but GitHub Actions passed the Linux image build, container HTTP/assets smoke checks and fresh/repeated MySQL 8.4 migrations. Keep requiring green CI on each release commit. This does not verify Railway's network, configuration or live SMTP/API email delivery; those still need the live tests below. No local records were copied into CI.
3. No actual Railway domain/database/variables exist yet. You must configure the new hosted-test environment and shared encryption key, bootstrap a private admin, and complete live tests below.
4. Browser visual/accessibility testing remains outstanding. Existing screenshots are not proof of the hosted CSP/proxy/forms behavior. Grading/cohort and other unfinished academic functionality documented elsewhere are not completed by this deployment task.

Railway now marks legacy `railway.json`/`railway.toml` config as deprecated for new work. This preparation uses the supported Dockerfile plus explicit service settings, avoiding a legacy config that could accidentally force the web command onto the worker. [Railway configuration reference](https://docs.railway.com/config-as-code/reference).

## 1. Create a private GitHub repository, without deploying

1. In GitHub create **New repository**, choose a name such as `nexora-cms`, select **Private**, and leave automatic README/license/gitignore unchecked because the project already contains its own files. Do not add real student records, screenshots of private data or credentials.
2. In the project root on your Mac:

```zsh
source .venv/bin/activate
python -m pytest -q
node tests/test_admissions_selection.mjs
node tests/test_contact_form.mjs
python -m pip check
git init -b main
git check-ignore -v .env .demo-password .venv .local
git add --dry-run .
```

3. Review the proposed filenames privately. `.env`, `.env.*` secrets, `.venv`, `.ven`, `.demo-password`, `.local`, `.eml`, keys, database files/dumps, backups and generated verification evidence must be absent. `.env.example` and `.env.production.example` are intentionally included and contain only blank/example values. Reviewed `mysql_setup.sql`/`mysql_history_guards.sql` are source scripts, not dumps. `.gitignore` does not untrack files previously committed; this folder currently has no history, but inspect history if using another checkout.
4. Only after review:

```zsh
git add .
git diff --cached --stat
git status --short
git commit -m "Prepare Nexora hosted test deployment"
git remote add origin https://github.com/YOUR-USERNAME/nexora-cms.git
git push -u origin main
```

Authenticate with GitHub's normal secure UI/credential manager; never put a token into the remote URL. These commands are instructions, not commands already executed here.

5. Open GitHub → Actions → **Nexora checks** and wait for success. The workflow uses a new disposable MySQL database and no project secrets. It has no deploy job. Enable branch protection/rulesets where available: PR reviews and the `Nexora checks / tests` check for `main`. If your GitHub plan restricts rules for private repositories, keep a manual review/checklist gate.

## 2. Create an isolated Railway test environment

Only do this when you decide to deploy. It may incur hosting charges.

1. Create an **empty Railway project** and a `hosted-test` environment. Do not use an instant GitHub deploy flow. Create empty `web` and `email-worker` services so settings can be configured before the first release. [Railway's empty-service setup](https://docs.railway.com/guides/deploying-a-monorepo).
2. Add a **new MySQL service**, named `MySQL`. Confirm its official MySQL image is version **8.4** (not a future major); retain its volume. Use its new hosted database, optionally naming it `nexora_hosted_test` when first configuring the fresh service. Keep DB networking private; do not expose its TCP proxy for this workflow. Configure backups/snapshots before relying on it. [Railway MySQL variables](https://docs.railway.com/databases/mysql).
3. Do **not** import local dumps, mount the local data directory, copy local users/sessions, run `app.seed`, or copy the local DATABASE_URL. Local development continues using the original Mac `.env` and `nexora_cms`. Hosted data is a separate fresh database.
4. Connect both empty services to the **private** repository, granting the Railway GitHub app access to that repository only. Keep changes staged until configuration is complete. If prompted for a deployment approval, do not approve yet.
5. On **both** app services disable GitHub **Autodeploy**. Use a dedicated `release` branch as the source. Pushes to development branches must not deploy. Disable PR preview environments and automatic image updates for app services. Enable **Wait for CI** where available as an additional gate, not a substitute for manual checks. [Railway manual deployment controls](https://docs.railway.com/deployments/github-autodeploys).
6. Create the release branch from an already green, reviewed main commit when ready:

```zsh
git switch -c release
git push -u origin release
git switch main
```

Wait for CI on the release commit too. Do not approve the initial Railway deployment until the remaining configuration is finished. Configuration edits may stage a deployment; review exactly what applying them will do.

## 3. Configure services and variables

Use repository root `/`, Dockerfile builder and `Dockerfile`. Same code/image, separate commands:

| Setting | web | email-worker |
| --- | --- | --- |
| Start command | `python -m app.runtime web` | `python -m app.runtime worker` |
| Pre-deploy command | `python -m app.migrate` | **None** |
| Pre-deploy timeout | 300 seconds | None |
| Healthcheck | `/api/health`, 300-second timeout | **None** (no HTTP listener) |
| Replicas | 1 | 1 |
| Restart policy | On Failure, bounded retries (e.g. 10) | On Failure, bounded retries (e.g. 10) |
| Sleeping/serverless | Disabled while testing | Disabled; continuous polling required |
| Public networking | Generate one HTTPS domain | None |
| Private files | No volume needed | Capture only: private volume at `/data` |

Railway supplies `PORT`; do not hardcode 8002 in hosting. The Python entry point reads it directly. Uvicorn proxy processing is disabled because the application explicitly handles Railway's documented headers; do not add `--forwarded-allow-ips='*'` or expose a public TCP port bypassing the edge. [Railway edge headers](https://docs.railway.com/networking/public-networking/specs-and-limits).

Generate the web domain before the first successful release, then put its **exact** value in these variables on **both services**. Use `.env.production.example` as a checklist, not your private local `.env`:

| Variable | Value/purpose |
| --- | --- |
| `APP_ENV` | `production` even though this is a test website; enables strict checks |
| `PUBLIC_BASE_URL` | `https://YOUR-EXACT-DOMAIN.up.railway.app`, no path/query |
| `TRUSTED_HOSTS` | `YOUR-EXACT-DOMAIN.up.railway.app,healthcheck.railway.app`, no `*` or scheme |
| `TRUST_RAILWAY_PROXY` | `true` |
| `SESSION_SECURE` | `true` |
| `MYSQLHOST` | `${{MySQL.MYSQLHOST}}` |
| `MYSQLPORT` | `${{MySQL.MYSQLPORT}}` |
| `MYSQLUSER` | `${{MySQL.MYSQLUSER}}` |
| `MYSQLPASSWORD` | `${{MySQL.MYSQLPASSWORD}}` |
| `MYSQLDATABASE` | `${{MySQL.MYSQLDATABASE}}` |
| `MAIL_ENCRYPTION_KEY` | One new secret Fernet key, identical on web/worker; do not reuse/copy the local key |
| `EMAIL_RECIPIENT_ALLOWLIST` | Comma-separated exact approved tester email addresses **plus the admin inbox** |
| `ACTIVATION_HOURS`, `RESET_MINUTES` | `24`, `30` |
| `EMAIL_MAX_ATTEMPTS`, `EMAIL_LEASE_SECONDS` | `5`, `300` |
| `EMAIL_SENDS_PER_HOUR` | `100` or a lower test budget |
| `MAX_REQUEST_BYTES` | `65536` |
| `RAILWAY_DEPLOYMENT_DRAINING_SECONDS` | `30` to allow graceful exits |

Railway injects its own `RAILWAY_ENVIRONMENT_ID`; do not make one up. Do not also set DATABASE_URL when using the five component variables: DATABASE_URL takes precedence. Components safely support password punctuation without manual URL encoding. A correctly URL-encoded `mysql+pymysql://...` or Railway `mysql://...` DATABASE_URL is also supported, but never a local or public-proxy connection for these services. A dedicated app DB user with access only to the hosted schema is preferable; if Railway supplies an administrative DB user initially, keep it private and plan a separate runtime/migration-user hardening step.

Generate the encryption key **privately**. On macOS, this copies one newly generated key to your clipboard without displaying it (instruction only; it was not run here):

```zsh
source .venv/bin/activate
python -c 'import sys; from cryptography.fernet import Fernet; sys.stdout.buffer.write(Fernet.generate_key())' | pbcopy
```

Paste that same value into Railway's secret MAIL_ENCRYPTION_KEY variables on web/worker and your password manager, then clear the clipboard. Do not paste it in chat, commit it or include it in screenshots. The web and worker filesystems are separate/ephemeral, so automatic local `.local/mail.key` creation is deliberately refused in production. Preserve this key with hosted DB backups; do not rotate it casually while encrypted jobs remain.

For an initial **capture-only** launch: `EMAIL_MODE=capture`, `EMAIL_ENABLED=false`, `EMAIL_CAPTURE_DIR=/data/mail-capture` on both services. Attach a private volume to the worker only. Railway mounts volumes as root; for capture-mode worker set `RAILWAY_RUN_UID=0` **on the private worker only**, per Railway's volume guidance, or have an operator provision the mount for UID 10001 before running it non-root. Verify writing one private capture before relying on it. No volume is needed in SMTP-only mode. [Volume permissions](https://docs.railway.com/volumes).

For **Gmail sending** on an SMTP-eligible plan, configure privately on both services:

```dotenv
EMAIL_MODE=smtp
EMAIL_ENABLED=true
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USE_STARTTLS=true
SMTP_USERNAME=YOUR-SENDER-GMAIL
SMTP_PASSWORD=YOUR-GOOGLE-APP-PASSWORD
MAIL_FROM_NAME=Nexora College Admissions
MAIL_FROM_EMAIL=YOUR-SENDER-GMAIL
ADMISSIONS_ADMIN_EMAIL=YOUR-PRIVATE-ADMIN-INBOX
```

These are placeholders, not usable credentials. App Passwords require Google's 2-Step Verification ([official instructions](https://support.google.com/accounts/answer/185833)). Capture jobs already queued remain capture after enabling SMTP; retain the worker's capture volume while any such jobs exist. Capture SENT messages do not get resent. Explicit failed-job retries adopt the current mode. No provider account was changed here.

Rate-limit defaults: admission/inquiry 20 per IP/hour plus 200 site-wide/hour; login 30/IP/minute plus 300 site-wide/minute and 20/identity/five minutes; forgot-password 5/IP/15 minutes plus 50 site-wide/15 minutes; activation/reset 15/IP/15 minutes plus site-wide limits. All counters live in the shared DB, so restarts and replicas do not reset them. Exact allowlisting blocks SMTP to arbitrary recipients, including activation/reset; blocked mail is a visible failed job rather than silent success. The website can still save an application outside the allowlist, but cannot email that address until explicitly approved. It is not a CAPTCHA or DDoS service; review Railway edge protections and add a challenge if public abuse appears.

## 4. First release and migrations

1. Inspect the release commit, green CI, new DB identity and pending Railway changes. Approve the **web service only** first. Its pre-deploy runs `python -m app.migrate` on the fresh hosted database, with private-network access. No local data import or account seeding occurs. A failure stops the release; do not stamp head, reset tables or disable migration checks to bypass it. [Railway pre-deploy behavior](https://docs.railway.com/deployments/pre-deploy-command).
2. The new app should become ready only after `/api/health` returns 200 and the DB migration matches the code head. `healthcheck.railway.app` is required in trusted hosts. Railway checks readiness at deployment, not continuous uptime; add external uptime monitoring later. [Healthcheck requirements](https://docs.railway.com/deployments/healthchecks).
3. Open a Railway **remote shell inside the deployed web container** (dashboard shell or `railway ssh` after selecting the correct project/environment/service). Do not use `railway run` on the Mac as a substitute: it runs locally and may load local `.env` or fail private DNS. In the container:

If using the CLI, install it yourself if needed, sign in and select the intended project. These commands do not deploy the app; the SSH step may ask you to register your public SSH key. Keep the private key on your Mac. [Official Railway SSH guide](https://docs.railway.com/cli/ssh).

```zsh
npm install -g @railway/cli
railway login
railway link
# Select the NEW project, hosted-test environment and web service.
railway ssh --environment hosted-test --service web
```

Inside that remote container:

```sh
python -m app.runtime check
```

The schema verification script is a repository CI tool, not shipped in the minimal runtime image. Use this private read-only check to confirm the hosted database has no imported or seeded users before bootstrap:

```sh
python -c "from app.database import SessionLocal; from app.models import User; from sqlalchemy import select,func; db=SessionLocal(); assert db.scalar(select(func.count()).select_from(User)) == 0; db.close(); print('Fresh hosted database: no seeded or imported users')"
```

4. Create the first admin in that remote, interactive shell:

```sh
python -m app.bootstrap_admin --confirm-hosted-test
```

Enter a private email and a new unique 12+ character password at the hidden prompts. Store it in a password manager; do not use `.demo-password`, a normal Gmail password, shared `nexora`, or demo `admin@nexora.test`. The command refuses to replace an existing admin or run without a TTY. If Railway's shell does not provide a TTY, use a proper interactive `railway ssh` session; do not pipe passwords or add command-line password options.

5. Approve the **worker** release from the **same commit** after the web migration succeeds. Do not give it a public domain, HTTP healthcheck or automatic migration command. Stop/pause the old worker before incompatible schema changes in later releases. Existing leases recover interrupted deliveries, but SMTP cannot guarantee exactly-once delivery if a process dies after acceptance and before status commit.
6. In its remote shell run `python -m app.email_worker --check-smtp` only after configuring/enabling Gmail on an eligible plan. This checks TLS/auth without sending. Then submit an inquiry to your own allowlisted inbox and inspect its acknowledgment/admin job states. Confirm actual inbox delivery, not merely SMTP acceptance.

MySQL DDL is not fully transactional. The migration lock prevents concurrent runners, but a failed DDL step may be partially applied. Stop and inspect privately; migration 0014 supports resuming its known partial steps. Other revisions are not universally resumable. Take backups before future migrations and test upgrades in a separate disposable environment. All destructive downgrades remain disabled; rolling back an app image does not undo schema changes.

## 5. Public URLs and live acceptance tests

All URLs use the same configured HTTPS origin:

| Purpose | Path |
| --- | --- |
| Website | `/`, `/about`, `/courses`, `/contact` |
| Four courses | `/courses/bca`, `/courses/mca`, `/courses/bsc-it`, `/courses/msc-it` |
| Apply with selection | `/admissions?course=bca` (or mca/bsc-it/msc-it) |
| Application confirmation | Inline successful `/admissions` form response with reference; no public lookup exposing decisions/PII |
| Login | `/login` |
| Activation | `/activate#token=...` (single use; never add tokens to query strings/logs) |
| Forgot/reset | `/forgot-password`, `/reset-password#token=...` |
| Portal | `/portal` → existing role portal |
| Readiness | `/api/health` |

Before sharing:

1. Confirm HTTPS, four course pages/images, navigation, correct Apply Now selection, contact details and mobile/keyboard usability. `/docs`, `/redoc`, `/openapi.json` are disabled in production.
2. Log in privately as the bootstrapped admin. Verify HttpOnly, Secure, SameSite=Lax session cookies; no password/DB/SMTP secrets in page source or browser console. No CORS middleware is needed: cross-origin requests are not allowed; authenticated writes still require the session CSRF token and allowed Origin. Requests with a foreign Host/Origin must fail.
3. Submit a clearly labeled synthetic application using your own **allowlisted real inbox**. Check DB-driven admin counts/list, duplicate-submit reference, captured/sent emails, approval → one inactive account/profile/enrollment/Student ID → activation → ID/email login → owned dashboard → logout. Reject a separate application and confirm no account was created; internal notes must not appear in applicant emails. No tuition obligation should be generated.
4. Create one faculty tester via the admin faculty form using a **different unique password**; grant only faculty access. Create student testers through admissions/activation with their own distinct passwords. Do not publish admin credentials in the repository, homepage, guide or group chat; share credentials only with each intended tester privately.
5. Test Forgot Password with your own inbox, single-use/reused/expired links, session invalidation and student/faculty denial on admin endpoints. Do not use real college records for testing.
6. Submit a Contact inquiry and confirm acknowledgement/admin notification, portal notification, status and note history. Test validation errors and one controlled failed-email retry in a disposable test environment; do not deliberately flood Gmail to test limits.
7. Restart/redeploy web and worker separately; log in again, verify persistence/worker recovery/shared key, and check that no local records or public default accounts appeared. Inspect sanitized logs and admin Email Outbox. Do not share the site until these checks pass.

## 6. Ongoing updates, logs and rollback

Develop on feature branches locally; push/PR into `main`, run CI, review, then fast-forward `release` only when approved:

```zsh
git switch main
git pull --ff-only
git switch release
git merge --ff-only main
git push origin release
git switch main
```

With autodeploy **disabled on both services**, that push does not deploy. Check the release SHA's Actions result, backup hosted MySQL, review migrations and manually use **Deploy Latest Commit** on web, then worker. Ensure both use the same release SHA. Do not connect unfinished branches or add Railway deploy tokens to CI. Even if Wait for CI is enabled, retain this human approval gate; manual deployment approval still requires checking the exact green SHA.

Logs go to stdout/stderr. App request logs contain a generated request ID, method, route template, status and duration; no query values, submitted bodies, passwords or account links. Uvicorn access logs are disabled, SQL parameters hidden and request errors sanitized. Use the response X-Request-ID for correlation. Review Railway log access separately; never enable SMTP debug output or paste environment dumps. Admin → Email Outbox shows mode, attempts, queued/sent/failed states and sanitized errors. SMTP acceptance is not proof of inbox delivery.

Healthcheck failures, repeated worker crashes, failed outbox jobs or email budget exhaustion need operator attention. Configure monitoring/alerts; bounded Railway restart retries can eventually stop a failing worker. Plan periodic expired session/token/rate-bucket and capture-file retention without deleting admission/decision audit history. No automated pruning or destructive cleanup is installed here.

For a bad release, pause the worker, keep data/backups, and roll back only to a schema-compatible known-good app commit; fix forward for migrations. Never delete/recreate the hosted database to fix a deployment. Later production data must use a separate environment/database/key/inboxes, not a clone of local development records without approval.

## Files and verification status

Created: Dockerfile, .dockerignore, .env.production.example, requirements.lock, .github/workflows/tests.yml, app/settings.py, deployment_security.py, runtime.py, migrate.py, bootstrap_admin.py, scripts/verify_hosted_schema.py, tests/test_deployment.py and this runbook. Updated: .gitignore, app/database.py, main.py, security.py, mail_service.py, email_worker.py, seed.py, migrations/env.py, tests/test_phase2a.py, README.md and IMPLEMENTATION_CHECKLIST.md.

Local results: **96 backend tests pass**, with one existing Starlette/httpx deprecation warning. Coverage includes production fail-closed settings, safe MySQL URL encoding, trusted hosts/proxy identity, body limits/security headers, Secure cookies/origin checks, shared form/mail budgets, SMTP recipient restriction, guarded admin bootstrap, canonical token URLs, the explicit migration runner preserving records/no seed and PORT-aware startup. Gitignore tests use a disposable scratch Git directory, not this project or a GitHub repository. Existing admissions/academic tests, both public-form JS behavior checks, all JS/Python syntax checks, workflow YAML parsing and dependency integrity pass. No real SMTP message, hosted account operation, local MySQL migration or data transfer was performed for this preparation. Docker image, fresh hosted MySQL, GitHub Actions execution and live browser/email acceptance tests remain pending and must pass before sharing.

An additional **read-only local MySQL smoke check** verified the existing migration head, health endpoint, homepage, login/admissions, programme page and static JS using the updated code. It performed no data writes or email sends. The already-running local server/worker were not restarted for this preparation.
