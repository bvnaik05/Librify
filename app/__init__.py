from flask import Flask
from app.config import Config
from app.database import init_db

def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)
    app.url_map.strict_slashes = False
    init_db(app)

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

    return app
