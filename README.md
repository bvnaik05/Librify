# Librify

A library management system — catalogue, circulation, members, acquisitions,
fines, a member self-service portal, and daily due-date email reminders. Built
with Flask (application-factory pattern) on SQLite, served in production by
[waitress](https://docs.pylonsproject.org/projects/waitress/).

---

## Project layout

```
app/                    Application package (the factory lives in app/__init__.py)
  config.py             Env-driven config; dev vs production switch
  database.py           SQLite connection handling (WAL, pragmas)
  extensions.py         Flask-Limiter instance
  routes/               Blueprints: auth, api, users, pages, portal
  services/             Business logic
  repositories/         SQL data access
  sql/schema.sql        Database schema
  static/  templates/   Front-end assets and Jinja templates
run.py                  Entry point (dev server, or waitress in production)
wsgi.py                 WSGI entry point for an external server manager
scripts/
  migrations/           One-off historical schema migrations (already applied)
  seeds/                Sample-data seeders
  maintenance/          optimize_db, catalogue import, category backfill
  send_due_reminders.py  Standalone reminder runner (or use `flask send-reminders`)
```

All scripts in `scripts/` are meant to be **run from the repository root** and
honour the `DATABASE_PATH` environment variable (defaulting to `./librify.db`),
matching the app config. Example: `python scripts/maintenance/optimize_db.py`.

---

## Local development

```bash
python -m venv venv
venv/Scripts/activate            # Windows;  source venv/bin/activate on macOS/Linux
pip install -r requirements.txt

cp .env.example .env             # then edit .env (see below)
python run.py                    # http://127.0.0.1:5000
```

With `LIBRIFY_ENV` unset (or `development`), `run.py` starts Flask's reloader and
debugger on `127.0.0.1:5000`.

---

## Production deployment

The app hardens itself automatically when `LIBRIFY_ENV=production`: no debugger,
secure/HTTPS-only session cookies, HSTS, and `ProxyFix` (trusts one reverse-proxy
hop for the real client IP and scheme).

1. **Set the environment** (in `.env` or the process manager):

   | Variable | Required | Notes |
   |----------|----------|-------|
   | `LIBRIFY_ENV` | yes | Set to `production`. |
   | `SECRET_KEY` | **yes** | App refuses to start without it in production. Generate: `python -c "import secrets; print(secrets.token_hex(32))"` |
   | `DATABASE_PATH` | recommended | Absolute path on a **persistent volume**, e.g. `/var/lib/librify/librify.db`. |
   | `PORT` | optional | Port waitress binds (default `8080`). |
   | `GOOGLE_CLIENT_ID` | optional | Enables "Sign in with Google". |
   | `RAZORPAY_KEY_ID` / `RAZORPAY_KEY_SECRET` | optional | Enables online membership payments. |
   | `SMTP_HOST` / `SMTP_PORT` / `SMTP_USER` / `SMTP_PASSWORD` / `SMTP_FROM` | optional | Sends real reminder email; without `SMTP_HOST` the reminder runs in console (print) mode. |

2. **Install and serve**:

   ```bash
   pip install -r requirements.txt
   LIBRIFY_ENV=production python run.py           # waitress on $PORT (default 8080)
   # or point a process manager at the WSGI app:
   waitress-serve --port=8080 wsgi:app
   ```

3. **Front it with a TLS-terminating reverse proxy** (nginx / Caddy / a PaaS
   router) that forwards `X-Forwarded-*`. The app trusts exactly one proxy hop.

4. **Bootstrap the first admin** (a fresh database has no way in otherwise):

   ```bash
   flask --app run create-admin --username admin --full-name "Head Librarian"
   ```

5. **Schedule the daily reminder** (books due tomorrow). It also fires
   automatically once per day (~08:00 local) from a background pass, but a cron
   entry is the reliable path:

   ```bash
   flask --app run send-reminders            # add --dry-run to preview
   ```

### Database & backups

SQLite in WAL mode. Back up the database file **together with its `-wal` and
`-shm` sidecars**, or use a consistent snapshot:

```bash
sqlite3 librify.db ".backup '/backups/librify-$(date +%F).db'"
```

### Scaling note

The rate limiter uses in-memory storage, which is correct for a **single**
waitress/gunicorn process. If you run multiple worker processes, point
`limiter`'s `storage_uri` at Redis so counters are shared (see
[app/extensions.py](app/extensions.py)).

---

See [PRODUCTION_CHECKLIST.md](PRODUCTION_CHECKLIST.md) for a go-live checklist.
