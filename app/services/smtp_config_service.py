"""
Per-library outbound email configuration.

The library sends due-date / overdue reminders from *its own* mailbox — the
librarian supplies their address and an app password during onboarding (or
later in Settings). We only ask them to pick a provider; the SMTP host/port are
filled in from a preset. The app password is encrypted at rest (Fernet, key
derived from the Flask SECRET_KEY) and only decrypted in memory to send.

Resolution order used by the email service:
  1. This library's saved config, if enabled  → send from the library's mailbox
  2. Environment SMTP_* config, if set         → deployment-wide fallback
  3. Neither                                    → console mode (logs, no send)
"""
import base64
import hashlib
import logging
import smtplib
from email.message import EmailMessage
from email.utils import formataddr

from cryptography.fernet import Fernet, InvalidToken
from flask import current_app

from app.database import get_db
from app.services import library_service

logger = logging.getLogger(__name__)


# Known providers → SMTP host/port. Keeps the librarian from having to know
# these. "custom" is intentionally omitted: the whole point is zero-config.
PROVIDERS = {
    'gmail':   {'label': 'Gmail / Google Workspace', 'host': 'smtp.gmail.com',     'port': 587, 'tls': True,
                'help': 'Create an App Password at myaccount.google.com/apppasswords (needs 2-Step Verification).'},
    'outlook': {'label': 'Outlook / Microsoft 365',  'host': 'smtp.office365.com',  'port': 587, 'tls': True,
                'help': 'Use an app password from your Microsoft account security settings.'},
    'yahoo':   {'label': 'Yahoo Mail',               'host': 'smtp.mail.yahoo.com', 'port': 587, 'tls': True,
                'help': 'Generate an app password in Yahoo Account Security.'},
    'zoho':    {'label': 'Zoho Mail',                'host': 'smtp.zoho.com',       'port': 587, 'tls': True,
                'help': 'Create an app-specific password in Zoho Mail settings.'},
}


def providers_public():
    """Provider list for the UI dropdown (no secrets)."""
    return [{'key': k, 'label': v['label'], 'help': v['help']} for k, v in PROVIDERS.items()]


# ── Encryption (Fernet key derived from SECRET_KEY) ─────────────────────────

def _fernet():
    secret = current_app.config['SECRET_KEY'].encode('utf-8')
    key = base64.urlsafe_b64encode(hashlib.sha256(secret).digest())
    return Fernet(key)


def _encrypt(plaintext):
    return _fernet().encrypt(plaintext.encode('utf-8')).decode('ascii')


def _decrypt(token):
    try:
        return _fernet().decrypt(token.encode('ascii')).decode('utf-8')
    except (InvalidToken, Exception):
        # Wrong SECRET_KEY (e.g. rotated) → treat as unconfigured rather than crash.
        logger.warning('Could not decrypt stored SMTP password (SECRET_KEY changed?)')
        return None


# ── Schema upkeep (idempotent; new columns on the single library row) ───────

_SMTP_COLUMNS = {
    'smtp_provider': 'TEXT',
    'smtp_email': 'TEXT',
    'smtp_password_enc': 'TEXT',
    'reminders_enabled': 'INTEGER DEFAULT 0',
}


def ensure_columns(db):
    existing = {r['name'] for r in db.execute('PRAGMA table_info(library)').fetchall()}
    for col, decl in _SMTP_COLUMNS.items():
        if col not in existing:
            db.execute(f'ALTER TABLE library ADD COLUMN {col} {decl}')


# ── Read config ─────────────────────────────────────────────────────────────

def get_email_config():
    """Non-secret view of the library's email config for the UI."""
    db = get_db()
    ensure_columns(db)
    lib = library_service.get_library()
    if not lib:
        return {'configured': False, 'enabled': False, 'provider': None,
                'email': None, 'providers': providers_public()}
    keys = lib.keys()
    provider = lib['smtp_provider'] if 'smtp_provider' in keys else None
    email = lib['smtp_email'] if 'smtp_email' in keys else None
    enabled = bool(lib['reminders_enabled']) if 'reminders_enabled' in keys else False
    return {
        'configured': bool(email and provider),
        'enabled': enabled,
        'provider': provider,
        'provider_label': PROVIDERS.get(provider, {}).get('label') if provider else None,
        'email': email,
        'providers': providers_public(),
    }


def get_effective_smtp():
    """Resolve the SMTP params to actually send with (incl. decrypted password),
    or None to fall through to env/console. Library config wins when enabled."""
    db = get_db()
    ensure_columns(db)
    lib = library_service.get_library()
    if not lib:
        return None
    keys = lib.keys()
    if not ('reminders_enabled' in keys and lib['reminders_enabled']):
        return None
    provider = lib['smtp_provider'] if 'smtp_provider' in keys else None
    email = lib['smtp_email'] if 'smtp_email' in keys else None
    enc = lib['smtp_password_enc'] if 'smtp_password_enc' in keys else None
    preset = PROVIDERS.get(provider)
    if not (preset and email and enc):
        return None
    password = _decrypt(enc)
    if password is None:
        return None
    return {
        'host': preset['host'], 'port': preset['port'], 'use_tls': preset['tls'],
        'user': email, 'password': password, 'from': email,
    }


# ── Save + verify ───────────────────────────────────────────────────────────

class SmtpConfigError(ValueError):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def _send_test(host, port, use_tls, user, password, from_addr, library_name):
    """Send a verification email; raise SmtpConfigError with a friendly message
    on any failure so the caller can surface it and NOT enable a broken config."""
    msg = EmailMessage()
    msg['From'] = formataddr((library_name, from_addr))
    msg['To'] = user
    msg['Subject'] = f'{library_name} — email reminders are working ✓'
    msg.set_content(
        f"This is a test from {library_name}.\n\n"
        f"Your library's email is now set up to send automatic due-date "
        f"reminders and overdue notices to members from this address.\n\n"
        f"— {library_name}"
    )
    try:
        with smtplib.SMTP(host, port, timeout=20) as smtp:
            if use_tls:
                smtp.starttls()
            smtp.login(user, password)
            smtp.send_message(msg)
    except smtplib.SMTPAuthenticationError:
        raise SmtpConfigError(
            'The email or app password was not accepted. For Gmail/Outlook you '
            'must use an app password, not your normal login password.')
    except (smtplib.SMTPException, OSError) as e:
        raise SmtpConfigError(f'Could not reach the mail server: {e}')


def save_email_config(provider, email, app_password):
    """Validate, send a test email, and (only on success) store the encrypted
    password and enable reminders. Returns the public config on success."""
    db = get_db()
    ensure_columns(db)
    lib = library_service.get_library()
    if not lib:
        raise SmtpConfigError('Library is not set up yet', 409)

    provider = (provider or '').strip().lower()
    email = (email or '').strip()
    app_password = (app_password or '').replace(' ', '')   # app passwords shown with spaces

    preset = PROVIDERS.get(provider)
    if not preset:
        raise SmtpConfigError('Please choose a valid email provider')
    if '@' not in email:
        raise SmtpConfigError('Please enter the library email address')
    if not app_password:
        raise SmtpConfigError('Please enter the app password for this mailbox')

    library_name = lib['name']
    # Verify before persisting — a broken config never gets enabled.
    _send_test(preset['host'], preset['port'], preset['tls'],
               email, app_password, email, library_name)

    db.execute(
        '''UPDATE library
           SET smtp_provider = ?, smtp_email = ?, smtp_password_enc = ?, reminders_enabled = 1
           WHERE id = ?''',
        (provider, email, _encrypt(app_password), lib['id'])
    )
    db.commit()
    logger.info('Email reminders enabled for library via %s (%s)', provider, email)
    return get_email_config()


def disable_email_config():
    """Turn reminders off without discarding the saved address."""
    db = get_db()
    ensure_columns(db)
    lib = library_service.get_library()
    if lib:
        db.execute('UPDATE library SET reminders_enabled = 0 WHERE id = ?', (lib['id'],))
        db.commit()
    return get_email_config()
