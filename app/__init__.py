from flask import Flask, redirect
from app.config import Config
from app.database import init_db

def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)
    init_db(app)

    from app.routes.books import books_bp
    from app.routes.members import members_bp
    from app.routes.circulation import circ_bp
    from app.routes.auth import auth_bp
    from app.routes.acquisition import acquisition_bp
    from app.routes.api import api_bp

    app.register_blueprint(books_bp)
    app.register_blueprint(members_bp)
    app.register_blueprint(circ_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(acquisition_bp)
    app.register_blueprint(api_bp)

    @app.route('/')
    def index():
        return redirect('/books/')

    return app