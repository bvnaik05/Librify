import gzip
import logging
import threading
import time
from flask import Flask, request, jsonify
from werkzeug.middleware.proxy_fix import ProxyFix
from app.config import Config
from app.database import init_db
from app.extensions import limiter

# Response types worth gzipping — JSON APIs, HTML pages and the (large)
# e-book payloads. Images/fonts are already compressed formats.
_COMPRESSIBLE_TYPES = ('text/', 'application/json', 'application/javascript', 'image/svg+xml')
_MIN_COMPRESS_BYTES = 1024

# How often the membership-upkeep automations actually run. They were firing on
# every request (three DB passes + commits each time); nothing they do needs
# sub-minute freshness, so we throttle to at most once per interval.
_AUTOMATION_INTERVAL_SECONDS = 60
_automation_lock = threading.Lock()
_last_automation_run = 0.0


def _register_admin_cli(app):
    """`flask create-admin` — bootstrap the first staff/admin account.

    With real auth restored, a fresh database has no way in until one admin
    exists. Run once after deploy, e.g.:
        flask --app run create-admin --username admin --full-name "Head Librarian"
    You'll be prompted for the password (hidden input).
    """
    import click

    @app.cli.command('create-admin')
    @click.option('--username', prompt=True)
    @click.option('--full-name', prompt='Full name')
    @click.option('--role', default='admin', type=click.Choice(['admin', 'staff']))
    @click.password_option()
    def create_admin(username, full_name, role, password):
        from app.services import user_service
        try:
            user_service.create_user({
                'username': username,
                'password': password,
                'full_name': full_name,
                'role': role,
            })
        except ValueError as e:
            raise SystemExit(f'Could not create user: {e}')
        click.echo(f"Created {role} '{username}'.")


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)
    app.url_map.strict_slashes = False
    init_db(app)

    # Logging: emit to stdout at INFO so the platform/log collector captures it.
    logging.basicConfig(
        level=logging.INFO if not app.config['DEBUG'] else logging.DEBUG,
        format='%(asctime)s %(levelname)s %(name)s: %(message)s',
    )

    # Behind a reverse proxy (nginx/Caddy/PaaS) in production, trust one hop of
    # X-Forwarded-* so Flask sees the real client IP (rate limiting) and https
    # scheme (secure-cookie + correct redirects).
    if app.config['IS_PRODUCTION']:
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_port=1)

    limiter.init_app(app)

    from app.routes.auth import auth_bp
    from app.routes.api import api_bp
    from app.routes.users import users_bp
    from app.routes.pages import pages_bp
    from app.routes.portal import portal_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(api_bp)
    app.register_blueprint(users_bp)
    app.register_blueprint(pages_bp)
    app.register_blueprint(portal_bp)

    _register_admin_cli(app)

    @app.errorhandler(404)
    def _not_found(e):
        if request.path.startswith(('/api/', '/portal/api/')):
            return jsonify({'error': 'Not found'}), 404
        return 'Not found', 404

    @app.errorhandler(500)
    def _server_error(e):
        # Log the real traceback server-side, but never leak internals to the
        # client. (In debug mode Flask's interactive debugger runs instead.)
        app.logger.exception('Unhandled server error')
        if request.path.startswith(('/api/', '/portal/api/')):
            return jsonify({'error': 'Internal server error'}), 500
        return 'Something went wrong. Please try again.', 500

    @app.after_request
    def _security_headers(resp):
        # Low-risk hardening headers applied to every response. (A strict CSP is
        # intentionally omitted for now — the UI relies heavily on inline styles
        # and handlers, so a CSP needs a dedicated pass to avoid breakage.)
        resp.headers.setdefault('X-Content-Type-Options', 'nosniff')
        resp.headers.setdefault('X-Frame-Options', 'SAMEORIGIN')
        resp.headers.setdefault('Referrer-Policy', 'strict-origin-when-cross-origin')
        if app.config['IS_PRODUCTION']:
            resp.headers.setdefault(
                'Strict-Transport-Security', 'max-age=31536000; includeSubDomains'
            )
        return resp

    def _run_automations_now():
        # Runs in its own app context (own DB connection via g) so it can
        # execute on a background thread without touching the request's state.
        with app.app_context():
            from app.repositories import member_repository
            from app.services import circulation_service, reservation_service
            circulation_service.run_fine_escalation()
            # Release reservation holds whose pickup window lapsed, passing the
            # copy to the next reserver — so a held book never stalls the queue.
            reservation_service.expire_stale_reservations()
            member_repository.sync_expired_statuses()

    @app.before_request
    def _run_membership_automations():
        # Unattended upkeep so admin never has to chase members manually:
        #   1. Escalate overdue loans — auto-suspend past the threshold, and
        #      auto-reinstate once the debt is cleared.
        #   2. Keep membership status in step with the expiry date.
        # Escalation runs first so a fresh reinstatement (→ Active) can then be
        # flipped to Expired by the expiry sync if the membership has also lapsed.
        # Static assets are skipped to avoid needless DB work.
        if request.endpoint == 'static':
            return

        # Throttle: run at most once per interval instead of on every request.
        global _last_automation_run
        now = time.monotonic()
        if now - _last_automation_run < _AUTOMATION_INTERVAL_SECONDS:
            return
        with _automation_lock:
            # Re-check under the lock so only one thread runs the pass per window.
            if time.monotonic() - _last_automation_run < _AUTOMATION_INTERVAL_SECONDS:
                return
            _last_automation_run = time.monotonic()

        # Hand the pass to a daemon thread so the request that happened to
        # trigger it doesn't pay for three DB sweeps — WAL keeps the
        # background writes from blocking this request's reads.
        threading.Thread(target=_run_automations_now, daemon=True).start()

    @app.after_request
    def _gzip_response(resp):
        # Transparent gzip for API/HTML responses — the catalogue JSON and
        # cached e-book HTML shrink ~5-10x, which is most of their latency on
        # anything slower than localhost.
        if (resp.direct_passthrough
                or not (200 <= resp.status_code < 300)
                or 'Content-Encoding' in resp.headers
                or not resp.mimetype
                or not resp.mimetype.startswith(_COMPRESSIBLE_TYPES)
                or 'gzip' not in (request.headers.get('Accept-Encoding') or '').lower()):
            return resp
        data = resp.get_data()
        if len(data) < _MIN_COMPRESS_BYTES:
            return resp
        compressed = gzip.compress(data, compresslevel=6)
        if len(compressed) >= len(data):
            return resp
        resp.set_data(compressed)
        resp.headers['Content-Encoding'] = 'gzip'
        resp.headers['Content-Length'] = str(len(compressed))
        resp.vary.add('Accept-Encoding')
        return resp

    return app
