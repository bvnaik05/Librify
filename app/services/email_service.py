"""
Outbound email via SMTP.

A single `send_email()` entry point used by the reminder agent (and available
to any future notification). Configuration comes from the Flask app config
(see Config.SMTP_*), which in turn reads environment variables / .env.

Graceful degradation: when no SMTP host is configured the service runs in
"console" mode — it logs the message it *would* have sent and reports success —
so the reminder agent can be developed and dry-run locally without a real mail
server, and a misconfigured deployment never crashes the nightly job.
"""
import logging
import smtplib
from email.message import EmailMessage
from email.utils import formataddr

from flask import current_app

logger = logging.getLogger(__name__)


def _resolve_smtp():
    """Effective SMTP params: the library's own mailbox first (set during
    onboarding / Settings), then the deployment-wide SMTP_* env config, else
    None → console mode. Returns a dict with host/port/use_tls/user/password/from."""
    # Per-library config (encrypted, librarian-supplied) takes precedence.
    try:
        from app.services import smtp_config_service
        lib_cfg = smtp_config_service.get_effective_smtp()
        if lib_cfg:
            return lib_cfg
    except Exception:
        logger.exception('Error reading library SMTP config; falling back to env')

    cfg = current_app.config
    if cfg.get('SMTP_HOST'):
        return {
            'host': cfg['SMTP_HOST'], 'port': cfg['SMTP_PORT'],
            'use_tls': cfg.get('SMTP_USE_TLS', True),
            'user': cfg.get('SMTP_USER') or None,
            'password': cfg.get('SMTP_PASSWORD') or '',
            'from': cfg.get('SMTP_FROM') or cfg.get('SMTP_USER') or 'no-reply@librify.local',
        }
    return None


def is_configured():
    """True when real SMTP (library or env) is available; else console mode."""
    return _resolve_smtp() is not None


def send_email(to_address, subject, body_text, from_name=None):
    """Send a plain-text email. Returns True on success (or console mode).

    Never raises for an individual send failure — logs and returns False so a
    batch job (e.g. reminders) can carry on with the rest of the recipients.
    """
    smtp_cfg = _resolve_smtp()
    from_addr = (smtp_cfg or {}).get('from') or 'no-reply@librify.local'
    sender = formataddr((from_name, from_addr)) if from_name else from_addr

    if not smtp_cfg:
        logger.info(
            'EMAIL (console mode — no SMTP configured)\n'
            '  From: %s\n  To: %s\n  Subject: %s\n%s',
            sender, to_address, subject, body_text,
        )
        return True

    msg = EmailMessage()
    msg['From'] = sender
    msg['To'] = to_address
    msg['Subject'] = subject
    msg.set_content(body_text)

    try:
        with smtplib.SMTP(smtp_cfg['host'], smtp_cfg['port'], timeout=30) as smtp:
            if smtp_cfg.get('use_tls'):
                smtp.starttls()
            if smtp_cfg.get('user'):
                smtp.login(smtp_cfg['user'], smtp_cfg['password'])
            smtp.send_message(msg)
        logger.info('Sent email to %s — %s', to_address, subject)
        return True
    except Exception:
        logger.exception('Failed to send email to %s', to_address)
        return False
