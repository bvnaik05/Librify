import os
from datetime import timedelta
from pathlib import Path


def _load_dotenv():
    """Minimal .env loader — no external dependency.

    Reads KEY=VALUE lines from a `.env` file at the project root into
    os.environ, without overriding variables already set in the real
    environment. This lets you drop GOOGLE_CLIENT_ID (and friends) in a
    local .env file instead of exporting shell variables every session —
    previously such a file was silently ignored, so Google Sign-In could
    never pick up its client ID.
    """
    env_path = Path(__file__).resolve().parent.parent / '.env'
    if not env_path.exists():
        return
    for raw in env_path.read_text(encoding='utf-8').splitlines():
        line = raw.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        key, _, value = line.partition('=')
        key = key.strip()
        if key.startswith('export '):          # tolerate `export KEY=value`
            key = key[len('export '):].strip()
        value = value.strip().strip('"').strip("'")   # strip optional quotes
        if key and key not in os.environ:
            os.environ[key] = value


_load_dotenv()

# Single switch that flips every prod-vs-dev default below. Set LIBRIFY_ENV=production
# in the deployment environment (or .env) to turn on the hardened settings.
IS_PRODUCTION = os.environ.get('LIBRIFY_ENV', 'development').strip().lower() == 'production'


class Config:
    IS_PRODUCTION = IS_PRODUCTION

    # In production the SECRET_KEY MUST come from the environment — a known
    # fallback would let anyone forge session cookies. Fail fast if it is
    # missing there. In dev a stable fallback keeps sessions valid across
    # restarts (a random key would log everyone out on every reload).
    _secret = os.environ.get('SECRET_KEY')
    if IS_PRODUCTION and not _secret:
        raise RuntimeError(
            'SECRET_KEY environment variable must be set when LIBRIFY_ENV=production'
        )
    SECRET_KEY = _secret or 'dev-insecure-key-change-me'

    # DB path is configurable so production can point at a persistent volume
    # outside the code directory.
    DATABASE = os.environ.get('DATABASE_PATH', 'librify.db')

    DEBUG = not IS_PRODUCTION

    # "Keep me signed in until I sign out": session.permanent is set at login,
    # and Flask refreshes the cookie on each request (SESSION_REFRESH_EACH_REQUEST
    # defaults to True), so this 400-day window rolls forward with every visit.
    PERMANENT_SESSION_LIFETIME = timedelta(days=400)
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = 'Lax'
    # Only send the session cookie over HTTPS in production. Left off in dev so
    # http://localhost keeps working.
    SESSION_COOKIE_SECURE = IS_PRODUCTION

    # Google Sign-In (OAuth). Create a Web client at
    # https://console.cloud.google.com/apis/credentials and set the env var;
    # the login page hides the Google button when this is empty.
    GOOGLE_CLIENT_ID = os.environ.get('GOOGLE_CLIENT_ID', '')

    # Razorpay (membership payments). When BOTH keys are set the member payment
    # screen switches to Razorpay Checkout and the payment is confirmed
    # automatically by verifying the callback signature — no manual admin
    # verification. Leave empty to fall back to the QR + manual-verify flow.
    # Get test/live keys at https://dashboard.razorpay.com/app/keys.
    RAZORPAY_KEY_ID = os.environ.get('RAZORPAY_KEY_ID', '')
    RAZORPAY_KEY_SECRET = os.environ.get('RAZORPAY_KEY_SECRET', '')
    RAZORPAY_ENABLED = bool(RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET)

    # Static assets never change without a redeploy — let browsers cache them.
    SEND_FILE_MAX_AGE_DEFAULT = timedelta(days=7)

    # ── Content-Security-Policy ────────────────────────────────────────────
    # Pragmatic, not strict. 'unsafe-inline' stays on script/style because the
    # UI leans on inline styles + handlers and Tailwind's CDN injects inline
    # <style> at runtime — a nonce/strict policy would need those removed first.
    # What this DOES buy: every external origin the app legitimately loads from
    # is allowlisted (so nothing else can be pulled in), and the high-value
    # surface is shut down — no <object>/<embed>, no <base> hijack, no framing
    # of the app, and forms can only post back to our own origin.
    #
    # Origins in use: Tailwind CDN (script), Google Sign-In (script/frame/style),
    # Razorpay Checkout (script/frame), Google Fonts (style + gstatic fonts),
    # Open Library covers (which 302-redirect to the Internet Archive, so
    # *.archive.org must be allowed too or the image is blocked mid-redirect),
    # Google avatar images (googleusercontent).
    #
    # Set CSP_ENABLED=false to disable quickly if a third-party integration
    # breaks — it's the first knob to try when Sign-In or Checkout misbehaves.
    CSP_ENABLED = os.environ.get('CSP_ENABLED', 'true').strip().lower() != 'false'
    CONTENT_SECURITY_POLICY = (
        "default-src 'self'; "
        "script-src 'self' 'unsafe-inline' https://cdn.tailwindcss.com "
        "https://accounts.google.com https://checkout.razorpay.com https://*.razorpay.com; "
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com https://accounts.google.com; "
        "font-src 'self' https://fonts.gstatic.com data:; "
        "img-src 'self' data: https://covers.openlibrary.org https://*.archive.org "
        "https://*.googleusercontent.com https://*.razorpay.com; "
        "connect-src 'self' https://accounts.google.com https://*.razorpay.com; "
        "frame-src https://accounts.google.com https://checkout.razorpay.com https://*.razorpay.com; "
        "frame-ancestors 'self'; base-uri 'self'; form-action 'self'; object-src 'none'"
    )

    # ── Email (SMTP) — powers the due-date reminder agent ──────────────────
    # Set these in the environment/.env to send real mail. When SMTP_HOST is
    # empty the email service runs in "console" mode: it prints each message it
    # would have sent instead of failing, so the reminder agent is safe to run
    # (and test) locally without a mail server.
    #   SMTP_HOST, SMTP_PORT (default 587), SMTP_USER, SMTP_PASSWORD
    #   SMTP_USE_TLS (default true), SMTP_FROM (falls back to SMTP_USER)
    SMTP_HOST = os.environ.get('SMTP_HOST', '').strip()
    SMTP_PORT = int(os.environ.get('SMTP_PORT', '587') or 587)
    SMTP_USER = os.environ.get('SMTP_USER', '').strip()
    SMTP_PASSWORD = os.environ.get('SMTP_PASSWORD', '')
    SMTP_USE_TLS = os.environ.get('SMTP_USE_TLS', 'true').strip().lower() != 'false'
    SMTP_FROM = os.environ.get('SMTP_FROM', '').strip() or SMTP_USER
