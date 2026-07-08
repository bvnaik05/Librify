# Production go-live checklist

Work top to bottom before exposing Librify to real users.

## Secrets & environment
- [ ] `LIBRIFY_ENV=production` is set in the deployment environment.
- [ ] `SECRET_KEY` is set to a fresh 32-byte random value (`python -c "import secrets; print(secrets.token_hex(32))"`) and is **not** the dev fallback.
- [ ] `.env` is present on the server but **not** committed (it is git-ignored).
- [ ] No real secrets are committed anywhere in git history.

## Database
- [ ] `DATABASE_PATH` points at a file on a **persistent** volume that survives redeploys.
- [ ] The database file and its directory are writable by the app user (WAL needs to create `-wal`/`-shm` sidecars).
- [ ] An automated backup job is running (`sqlite3 … .backup`), and a restore has been tested at least once.

## Serving & network
- [ ] App runs under waitress (`python run.py` with `LIBRIFY_ENV=production`, or `waitress-serve wsgi:app`) — **not** the Flask dev server.
- [ ] A TLS-terminating reverse proxy sits in front and forwards `X-Forwarded-Proto`/`-For` (ProxyFix trusts one hop).
- [ ] HTTPS works end-to-end; the session cookie is only sent over HTTPS (automatic in production) and HSTS is present.
- [ ] Only one app worker process is running, **or** the rate limiter has been moved to Redis storage.

## Accounts & access
- [ ] The first admin was created via `flask --app run create-admin` and the default/temporary password was changed.
- [ ] Any seed/sample data (`scripts/seeds/*`) has been removed or is intentionally kept.

## Integrations (only if used)
- [ ] `GOOGLE_CLIENT_ID` set, and the production HTTPS origin is added to the OAuth client's authorized origins.
- [ ] Razorpay keys are **live** keys (not `rzp_test_…`) if taking real payments.
- [ ] SMTP credentials verified by sending a real `flask --app run send-reminders --dry-run` then a live run; reminder cron/scheduler is installed.

## Verification
- [ ] `pip install -r requirements.txt` succeeds on a clean environment (requirements.txt is UTF-8).
- [ ] Admin login, a book issue/return, and a member-portal login have each been exercised against the production build.
- [ ] Server logs go to stdout and are captured by the platform/log collector.
- [ ] A 500 on an unknown error returns a generic message (no stack trace leaks to clients).
