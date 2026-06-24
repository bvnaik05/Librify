from flask import Flask
from app.config import Config
from app.database import init_db

def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)
    init_db(app)

    from app.routes.books import books_bp
    from app.routes.members import members_bp
    
    app.register_blueprint(books_bp)
    app.register_blueprint(members_bp)

    @app.route('/')
    def index():
        return 'Librify is running'

    from app.routes.circulation import circ_bp
    app.register_blueprint(circ_bp)

    return app