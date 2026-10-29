# Render Free + Aiven MySQL Free: reviewed test-deployment package

## Startup failure diagnostics

Unexpected startup failures report a fixed startup stage, exception types and
traceback module/function/line locations. They intentionally omit exception
messages, source lines, local variables, SQL, connection URLs and certificate
contents. Share these location-only lines when investigating failures; never
paste environment values. The explicit migration command uses the same reporter.

For the first reported Render `TypeError`, the original production Docker image
successfully completed verified MySQL TLS, migrations, bootstrap, admissions,
activation, role checks and restart in disposable containers. The hosted failure
has **not** been reproduced or identified from the type-only log. Do not assume
that changing a password, CA, TLS settings or database schema fixes it.
Before another authorized deployment, privately check that `DATABASE_URL` uses
`mysql+pymysql`, the Aiven connection hostname/port/database, a URL-encoded raw
password and only `charset=utf8mb4` as its query setting. Use exactly one CA source
(`MYSQL_SSL_CA_PEM` containing real multiline PEM, or `MYSQL_SSL_CA` pointing to a
secret file). Do not share these values or weaken verification. If it still
fails, location-only startup diagnostics are needed to identify the failing call.

29 October 2026. This is a production-mode **test website**, with free-tier availability limits. The user has approved committing and pushing this package after a repeat audit/test run. That approval does **not** authorize a Render deployment. No Render/Aiven/Brevo account or resource has been created by this implementation, no paid resource is defined, and local MySQL and `.env` remain untouched. Railway and local Gmail SMTP remain supported.

## What is implemented

- Same-origin HTML/CSS/vanilla JS and FastAPI remain unchanged in structure. Existing sessions, Argon2id, CSRF, role/ownership checks, admissions, enrollment, academic data and append-only histories are preserved. No model/table changes or new migration revision were needed.
- `python -m app.runtime render-web` validates production configuration, connects to the **hosted Aiven endpoint with verified TLS**, checks MySQL 8 and negotiated encryption, runs the existing Alembic chain under a database advisory lock, bootstraps the first admin once, and starts `app.main:app` on `0.0.0.0:$PORT`.
- Render metadata supplies the default canonical HTTPS origin and exact trusted hostname. Custom domains need explicit PUBLIC_BASE_URL and a TRUSTED_HOSTS list including the Render hostname and all verified domains Render may use for health checks. No Railway metadata is fabricated.
- Gmail SMTP remains `EMAIL_MODE=smtp` locally or on eligible Railway plans. Hosted Free delivery uses `EMAIL_MODE=brevo`, the fixed HTTPS transactional API, encrypted outbox and existing retries/leases/history. SMTP secrets are unnecessary on Render.
- Email batches start after successful non-asset/non-health requests and at web startup. There is no permanent polling loop, public cron endpoint, external keepalive, paid worker or disk.

## Render settings, after approval to push/deploy

Keep the current New Web Service page unlaunched until secrets, CA and first-admin setup are ready. Connect only the private Nexora repository, use **Docker**, repository root `/`, branch **main**, Free instance, and Docker Command:

```text
python -m app.runtime render-web
```

Use healthcheck `/api/health`. Do not set a paid pre-deploy command. The Dockerfile's default `web` command is retained for Railway; Render must use the override above. Set Auto-Deploy to **After CI Checks Pass**, not On Commit. `render.yaml` supplies these settings for later Blueprint use; it defines only one free web service. Enter Aiven's complete CA PEM in its private setup field before approving deployment. No database/worker/disk is provisioned by it.

Render's documented `RENDER=true`, `RENDER_SERVICE_ID`, `RENDER_EXTERNAL_HOSTNAME` and `RENDER_EXTERNAL_URL` are injected by the platform. The app validates them. `PORT` is supplied by Render (normally 10000), and the runtime reads it. Do not enter fake platform metadata. [Render environment reference](https://render.com/docs/environment-variables), [CI-gated deployment](https://render.com/docs/deploys).

## Exact environment names

Use `.env.render.example` as the checklist. Do not upload or overwrite the Mac's `.env`.

| Name | Required value / purpose |
| --- | --- |
| `APP_ENV` | `production` |
| `DEPLOYMENT_PLATFORM` | `render` |
| `DATABASE_URL` | New hosted Aiven `mysql+pymysql://...` URL; URL-encode username/password punctuation |
| `MYSQL_SSL_CA_PEM` | Aiven's complete multiline project CA certificate; accepted on the initial setup form |
| `SESSION_SECURE` | `true` |
| `MAIL_ENCRYPTION_KEY` | One new secret Fernet key; preserve across deploys and with DB backups |
| `EMAIL_MODE` | `brevo` |
| `EMAIL_ENABLED` | `true` for sending; `false` safely pauses opportunistic drains while leaving jobs queued |
| `EMAIL_PROCESSING` | `opportunistic` |
| `BREVO_API_KEY` | Private Brevo transactional API key |
| `MAIL_FROM_EMAIL` | Approved/verified Brevo sender email |
| `ADMISSIONS_ADMIN_EMAIL` | Real admin notification inbox |
| `EMAIL_RECIPIENT_POLICY` | `public` for saved-record recipient authorization; `allowlist` for strict staging |
| `EMAIL_RECIPIENT_ALLOWLIST` | Required only in allowlist mode; ignored for public delivery |

Before the **first** startup on an empty hosted user database, also set:

| Name | Value |
| --- | --- |
| `BOOTSTRAP_ADMIN_ENABLED` | `true` |
| `BOOTSTRAP_ADMIN_NAME` | Your private admin display name |
| `BOOTSTRAP_ADMIN_EMAIL` | A private admin email matching ADMISSIONS_ADMIN_EMAIL in public mode (allowlisted in staging) |
| `BOOTSTRAP_ADMIN_PASSWORD_HASH` | Strong Argon2id hash generated by the hidden-input utility below |

Remove these four bootstrap variables after the first successful private admin login. Subsequent starts detect the existing admin and do not need them. Existing admin passwords are never replaced, including after a reset or a restart with stale bootstrap values. A database with non-admin users but no admin is refused rather than modified automatically.

Optional settings and safe defaults:

| Name | Default / suggested test value |
| --- | --- |
| `PUBLIC_BASE_URL` | Defaults to RENDER_EXTERNAL_URL; override only for a verified custom domain |
| `TRUSTED_HOSTS` | Defaults to the exact RENDER_EXTERNAL_HOSTNAME; no wildcards |
| `MAIL_FROM_NAME` | Nexora College Admissions |
| `EMAIL_SENDS_PER_HOUR` | Default 100; template uses **30** |
| `EMAIL_SENDS_PER_DAY` | **250** attempts per UTC date; other traffic on the provider account also uses its quota |
| `EMAIL_DRAIN_MAX_JOBS` | **2**, hard configuration cap 5 |
| `EMAIL_DRAIN_BUDGET_SECONDS` | **8**, configuration cap 15 |
| `EMAIL_DRAIN_INTERVAL_SECONDS` | **15** minimum between batches |
| `EMAIL_MAX_ATTEMPTS` / `EMAIL_LEASE_SECONDS` | **5** / **300** |
| `ACTIVATION_HOURS` / `RESET_MINUTES` | **24** / **30** |
| `MAX_REQUEST_BYTES` | **65536** |
| `WEB_THREAD_TOKENS` | **4**, capped at 4 on Render to bound concurrent expensive sync work |
| `TRUSTED_PROXY_CIDRS` | Leave **unset** unless an operator has verified the immediate proxy networks |

Existing per-client and shared limits remain configurable through `ADMISSION_RATE_LIMIT`, `ADMISSION_GLOBAL_RATE_LIMIT`, `INQUIRY_RATE_LIMIT`, `INQUIRY_GLOBAL_RATE_LIMIT`, `LOGIN_RATE_LIMIT`, `LOGIN_GLOBAL_RATE_LIMIT`, `FORGOT_PASSWORD_RATE_LIMIT`, `FORGOT_PASSWORD_GLOBAL_RATE_LIMIT`, `ACTIVATION_RATE_LIMIT`, `ACTIVATION_GLOBAL_RATE_LIMIT`, `PASSWORD_RESET_RATE_LIMIT`, and `PASSWORD_RESET_GLOBAL_RATE_LIMIT`. Defaults remain in code; they need not all be entered.

Do not set Railway flags, EMAIL_CAPTURE_DIR, SMTP_USERNAME or SMTP_PASSWORD on Render Free. API configuration is checked even while delivery is paused, so complete the provider setup before launch instead of filling dummy credentials.

## Generate secrets privately

In your own macOS terminal, from the project root (instructions only; these do not change any database):

```zsh
source .venv/bin/activate
# New hosted outbox encryption key, copied without displaying it:
python -c 'import sys; from cryptography.fernet import Fernet; sys.stdout.buffer.write(Fernet.generate_key())' | pbcopy
```

Store it in Render's private MAIL_ENCRYPTION_KEY field and a password manager, then clear the clipboard. Do not copy the local mail key. Losing/rotating this key without a re-encryption plan makes existing encrypted outbox payloads unreadable.

For the admin password hash:

```zsh
python -m app.bootstrap_admin --generate-hash | pbcopy
```

The command prompts twice without echoing the password, enforces 12–128 characters with letters/numbers, and copies only its Argon2id hash. Choose a unique password in your password manager; never use the demo password or Gmail password. Paste the hash literally into BOOTSTRAP_ADMIN_PASSWORD_HASH, not into a public file or a shell command. Treat this hash as secret too. There is no public bootstrap endpoint, temporary shared password, seed invocation or account credential in the image.

## Aiven MySQL setup

After approval, create a **new Aiven MySQL Free service**, not a paid trial, on MySQL **8.4**. Do not import the Mac's data, dump, users, sessions or local DATABASE_URL. Use the fresh service's database, app user, host and actual port shown by Aiven. The free offering currently has 1 GB disk, 1 GB RAM, one node, a 76-connection limit and no SLA. It can be powered off after inactivity. Verify the account's displayed plan before creation. [Aiven Free limits](https://aiven.io/docs/products/mysql/concepts/mysql-free-tier).

Download its **project CA certificate**, then paste the complete multiline PEM into the private MYSQL_SSL_CA_PEM environment field before first startup. Alternatively, omit that field, add a Render Secret File named `aiven-ca.pem`, and set **MYSQL_SSL_CA=/etc/secrets/aiven-ca.pem**. Choose exactly one source; conflicting sources fail closed. This is a certificate, not your MySQL password; keep credentials out of files committed to Git. Configure available network filtering for Render's actual outbound network ranges and use the least-privileged hosted user that can perform the reviewed schema operations. [Render Secret Files](https://render.com/docs/configure-environment-variables).

Example URL, replace every placeholder privately:

```text
mysql+pymysql://HOSTED_USER:URL_ENCODED_PASSWORD@YOUR-HOST.aivencloud.com:HOSTED_PORT/defaultdb?charset=utf8mb4
```

The inline PEM or certificate path builds a Python SSLContext with CERT_REQUIRED, hostname checking and TLS 1.2 minimum. A file path can also be given by `ssl_ca` in the URL instead of the CA environment fields. Explicit verification-disabling or conflicting overrides are rejected. Certificates are not fetched from untrusted URLs, and there is no unverified TLS fallback. The app pool is limited to 3 persistent + 2 overflow connections per process. [Aiven's MySQL CA/identity requirements](https://aiven.io/docs/platform/concepts/tls-ssl-certificates).

## First migration and bootstrap

The Render start override performs setup **before opening the web listener**, so requests cannot race an uninitialized schema or public bootstrap screen. It validates production settings, the Aiven host suffix, certificate, MySQL 8 server and negotiated TLS; takes the existing MySQL migration lock; upgrades to Alembic head **0015**; and creates the initial admin under a separate database row lock.

The first admin is created only on an empty user database with explicitly enabled bootstrap and a strong Argon2id hash. The transaction writes a private bootstrap completion marker. Concurrent/repeated starts do not duplicate or reset accounts. Any conflict or setup failure stops startup and the public readiness check remains unhealthy. No local database fallback, automatic destructive downgrade, demo seeding or data import occurs. The existing interactive bootstrap remains available on hosts that support a proper shell.

Free services do not provide the paid pre-deploy command or shell, hence this explicit startup procedure. MySQL DDL itself is not fully transactional: if a migration fails, stop and inspect a hosted backup/schema before retrying. Revision 0014 supports its known partial-run recovery; not every older migration is universally resumable. Never use reset/drop/stamp-head to bypass a failure. [Render command availability](https://render.com/docs/deploys).

## Brevo HTTPS setup and honest delivery limits

Create a Brevo **Free** account, complete any account/transactional sending approval, register and verify the sender, and create an API key privately. Do not upgrade, enable paid extras or paste the key into chat. Its current free tier has 300 sends/day and provider branding. Multiple messages are used per workflow (applicant acknowledgment, admin notification, approval/activation), so the daily quota is not an application count. [Brevo free-plan limits](https://help.brevo.com/hc/en-us/articles/208580669-FAQs-What-are-the-limits-of-the-Free-plan).

An owned domain is not provisioned or purchased here. Brevo documents temporary rewriting for unauthenticated/free-address senders (for example, a Gmail sender may become an address on its transactional sending domain). That is not a promise of approval or inbox delivery; an authenticated owned domain is the stronger long-term option, but is not assumed to be free. Confirm your account's sender acceptance and real inbox delivery before sharing the site. Gmail SMTP locally remains unchanged. [Brevo sender rewriting requirements](https://help.brevo.com/hc/en-us/articles/14925263522578-Comply-with-Gmail-Yahoo-and-Microsoft-s-requirements-for-email-senders).

The adapter uses only `https://api.brevo.com/v3/smtp/email`, verified public HTTPS, no redirects/proxy environment override, and existing HTML/plain-text templates. API errors never log response bodies, addresses, keys or account links. 401/403/config errors fail safely; temporary transport/5xx errors retry; 429 honors a bounded retry delay. Saved-record recipient authorization (public mode) or a strict tester allowlist (staging mode), plus shared hourly/daily attempt budgets, apply before sending. No marketing contact import or tracking integration is added. [Brevo transactional API](https://developers.brevo.com/reference/send-transac-email).

Every attempt uses a stable, non-PII IdempotencyKey for that persisted outbox job. Brevo's documented deduplication TTL is **15 minutes**; retries outside that window or a crash after provider acceptance can still produce duplicates. SENT means provider acceptance, never guaranteed inbox delivery. Provider daily queueing/quotas can delay delivery after acceptance. [Brevo idempotency window](https://developers.brevo.com/changelog/2021/11/10).

## Opportunistic processing and proxy security

The queue in MySQL is the durable source of truth. A successful web request or startup may trigger **one** in-process batch. Another request cannot create a second concurrent batch in that process; MySQL row locks/SKIP LOCKED, claim fencing and existing leases protect cross-process claims. No critical email is represented only by a BackgroundTask. Sending occurs outside the application transaction, so provider outages do not discard an application.

Default batches start no more than every 15 seconds, process at most two jobs, and stop starting new jobs after an eight-second budget. An already-running job can extend that soft budget: HTTPS connect/read/write timeouts and MySQL connect/read/write/pool timeouts bound individual operations. Graceful shutdown waits for the current bounded batch; forced interruption leaves a lease that is recovered after five minutes. There is no timer promising a later batch: another real request or restart must trigger it.

Health probes and static assets do **not** trigger email processing. No artificial keepalive is installed. Admin → Email Outbox displays states and safe retry; refreshing a real admin page after the drain interval can trigger more pending work. EMAIL_ENABLED=false pauses the opportunistic processor without changing queued job states. Already captured jobs do not silently switch transports. After moving a fresh hosted site to Brevo, create new test workflows; do not import local captured jobs.

Render exposes HTTPS through its edge. The application selects its public scheme/origin from validated, server-controlled Render metadata and the optional explicit canonical URL, not from supplied X-Forwarded-Host/Proto, CF-Connecting-IP or X-Real-IP. By default it also ignores X-Forwarded-For. Rate limiting conservatively uses the socket peer, so users behind Render's proxy can share a bucket; per-account and site-wide budgets still apply. This sacrifices some per-user precision rather than allowing easy header spoofing. Do not set a wildcard trust range to change that.

If an operator independently verifies the immediate proxy CIDRs, TRUSTED_PROXY_CIDRS enables right-to-left traversal of the forwarded chain only when the socket peer is trusted; spoofed leftmost entries and malformed chains cannot select an arbitrary client identity. Render's internal proxy topology is not treated as a stable undocumented CIDR list. Uvicorn proxy_headers stays false. Cookies remain Secure/HttpOnly/SameSite=Lax, CSRF and canonical Origin checks remain in force, and trusted hosts remain exact.

## Free-tier and backup boundaries

- Render Free sleeps after 15 minutes without inbound traffic and can take about a minute to wake. An application may be saved while its email waits until later activity; **there is no guaranteed background delivery**. All pending payloads, statuses, sessions and admission history survive in MySQL, not the ephemeral web filesystem. [Render Free limits](https://render.com/docs/free).
- Render Free cannot run the separate continuous worker or attach a persistent disk; no paid substitute is created here. SMTP ports are blocked. The embedded processor is a development/test compromise, not an always-on mail SLA.
- Aiven Free storage/connection quotas, inactivity shutdown, maintenance and regional latency can make the website unavailable. Readiness fails closed while DB/TLS/schema checks fail. Monitor both dashboards and free quotas; do not enable a paid upgrade automatically.
- Use provider backups where available, confirm restore capabilities, and keep your own periodic **encrypted, private hosted MySQL exports**, with the matching mail encryption key stored separately. Never commit dumps or rely on Render's filesystem. Test a restore into a separate disposable hosted database, not the local or active test database. No export/restore/pruning is executed by this code.
- Expired activation/reset links remain invalid after delayed delivery. Admin resend creates a new single-use link and retains the existing audit trail. Do not extend token expiry indefinitely to hide delivery problems.

## Verification and remaining launch blockers

Local verification completed: **132 backend tests pass**, with one existing Starlette/httpx deprecation warning; both public-form JS tests, syntax checks and dependency integrity pass. Render tests cover platform metadata/fail-closed settings, spoofed headers, explicit proxy-chain trust, real TLS trust/hostname rejection, mocked Brevo responses/idempotency/allowlist, outage recovery, bounded single-flight drains, bootstrap preservation/refusal, and startup ordering. Existing admissions, roles, auth, CSRF, ownership and academic tests remain included.

Docker image **nexora-render-test** was built locally on Apple Silicon/Linux ARM64. `python -m scripts.verify_render_image --image nexora-render-test` then ran **production mode** against an entirely disposable Docker MySQL 8.4 network: verified TLS, fresh migrations, hashed admin bootstrap, public pages/assets, admissions/idempotency, CSRF, approval/enrollment, canonical encrypted activation, single-use setup, Student ID login, role isolation, notifications, and repeated startup preserving a changed admin password/accounts/enrollment all passed. The initial restart check exposed Docker reassigning its random published test port; the harness now re-reads the port and the repeated test passed. Test containers/network were removed; local MySQL and .env were never used by that script.

The final production image test also passed with **512 MB RAM / 0.1 CPU** imposed on the web container, **1 GB RAM** on disposable MySQL, and the inline CA PEM startup path. This is a small synthetic workflow check, not a load test or proof of actual Render/Aiven network availability. [Render Free compute limits](https://render.com/docs/compute-plans).

CI includes the same production-image test and must pass on the published main commit before deployment. No new dependencies or lockfile updates were needed. The pre-push audit checked all **126 Git-eligible files** and existing history for private-value/key patterns, with no matches. Private `.env`, mail keys/captures, virtual environments and databases remain excluded. Test containers/networks are removed by the harness. The user approved publication after the repeat local checks; remote verification is visible in the repository's GitHub Actions runs, without creating or deploying a Render service.

Remaining before launch: green CI for the approved commit and separate approval to deploy; actual Aiven Free provisioning/CA/connection; Brevo account/sender/API approval and successful real inbox delivery; private initial-admin configuration; Render secret files/env and live HTTPS/mobile/browser/role/reset/notification tests. Actual Render hosting and external email delivery have **not** been verified by local mocks or containers. Keep the service unlaunched until those setup requirements are satisfied.

Changed files: `app/settings.py`, `database.py`, `deployment_security.py`, `security.py`, `mail_service.py`, `email_worker.py`, `main.py`, `notification_api.py`, `runtime.py`, `migrate.py`, `bootstrap_admin.py`; added `app/tls.py`, `app/opportunistic_mail.py`; added `.env.render.example`, `render.yaml`, `tests/test_render_free.py`, `scripts/tls_test_support.py`, `scripts/verify_render_image.py`; updated Dockerfile, .gitignore, .env.example, .env.production.example, .github/workflows/tests.yml, frontend/js/admin-admissions.js, README.md and IMPLEMENTATION_CHECKLIST.md; added this guide. Existing model/migration files were not modified.

## Enable public transactional delivery on an existing Render service

Set `EMAIL_RECIPIENT_POLICY=public`, `EMAIL_MODE=brevo`, `EMAIL_ENABLED=true`,
`EMAIL_PROCESSING=opportunistic`. The existing `EMAIL_RECIPIENT_ALLOWLIST` can be
left unchanged or removed; it does not restrict public mode. Preserve the sender,
API key, encryption key, CA, database URL and all rate-limit settings. Existing
services connected directly to GitHub must set the new policy in Render's private
environment editor; changing render.yaml alone does not update those services.

Public mode binds each supported template/event to the current saved application,
inquiry or registered account address, and Admin notices to ADMISSIONS_ADMIN_EMAIL.
No arbitrary send API or client recipient override is introduced. Active accounts
alone can request reset emails, with existing generic responses and throttles.
Approval is the existing atomic account/enrollment/token transaction. Applicant
email syntax validation is not proof of mailbox ownership; the single-use emailed
activation token establishes control before activating the student account.

For strict staging, set `EMAIL_RECIPIENT_POLICY=allowlist` and configure exact
approved addresses. Changing recipient policy does not rewrite existing jobs or
reset applications, users, history, tokens or the database. Admin can retry an
existing failed job; public mode rechecks its saved recipient and logs admission
retry decisions in admission history. Do not repeatedly approve or create duplicate
applications to recover email delivery.

After CI and deployment, check public health/pages, submit one labeled synthetic
application to a mailbox you control, inspect the authorized Admin outbox, approve
it once, and check Brevo's transactional logs and mailbox receipt. Retry the existing
failed activation job once only if still FAILED. SENT proves API acceptance only,
not inbox receipt. Sleeping services, provider quotas and sender approval can delay
or prevent delivery. Existing expired/superseded activation links require the
separate rate-limited resend action, not new admissions or accounts.

### Safe Brevo rejection diagnostics

Failed/retrying outbox jobs now show the numeric Brevo HTTP status, a fixed error
category and an allowlisted provider code. Unknown codes become `unrecognized`;
raw response messages, request payloads, keys and activation links are never
stored in this field. Old error records are not rewritten. A subsequent authorized
retry is needed to obtain the new diagnostic; do not retry old superseded activation
links. HTTP acceptance still does not prove inbox delivery.

### Diagnose authentication without retrying email

Admin → Email Outbox → Check Brevo performs only authenticated GET /v3/account
and GET /v3/senders against the fixed provider HTTPS endpoint. It cannot send or
retry email, and does not trigger an opportunistic outbox drain. Admin role, CSRF
and a three-checks-per-minute limit protect the action. Results contain only key
format categories, the current recipient policy, numeric HTTP statuses, safe codes,
a sender-active boolean and a transactional-enabled boolean. Account profile,
sender lists, key values and raw provider responses are not returned.

Surrounding quotes, whitespace, non-ASCII characters and recognized SMTP-key
prefixes are rejected before provider access. Unknown key formats are reported,
not presumed invalid; only the provider can authenticate a key. The sender-active
check requires sender-read access, and account checks require account-read access;
a permission failure on those GET endpoints alone does not establish that sending
permissions are absent.

For confirmed send API HTTP 401 with IP blocking off, privately create a new
standard Brevo API key in Settings → SMTP & API → API Keys & MCP. Use the
transactional-email sending permission, plus account/sender read permissions for
the diagnostic checks. Do not create an SMTP or MCP key. Paste it directly into
Render BREVO_API_KEY without quotes, whitespace or a header prefix, save and
redeploy. Keep public policy, sender, encryption key and all DB settings intact.
Check Brevo again before any email retry. A valid key and active sender do not
prove an email was delivered. Existing failed jobs remain failed until explicitly
retried; never retry superseded activation links or create duplicate accounts.
