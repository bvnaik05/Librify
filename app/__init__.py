from flask import Flask
from app.config import Config
from app.database import init_db

def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)
    init_db(app)

    # Register blueprints
    from app.routes.books import books_bp
    app.register_blueprint(books_bp)

    @app.route('/')
    def index():
        return 'Librify is running'

    return app