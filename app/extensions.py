"""Flask extensions instantiated without an app, then bound in create_app().

Keeping the limiter here (rather than in __init__) avoids circular imports: the
auth route modules import `limiter` to decorate their views, and create_app
calls `limiter.init_app(app)`.
"""
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address

# No default limits — we only rate-limit the sensitive auth endpoints explicitly.
# In-memory storage is fine for a single-process waitress/gunicorn worker; if you
# scale to multiple workers, point storage_uri at Redis to share counters.
limiter = Limiter(
    key_func=get_remote_address,
    default_limits=[],
    storage_uri='memory://',
)
