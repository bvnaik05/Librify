from flask import Flask
from app.config import Config
from app.database import init_db

def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)
    
    # Initialise database connection handling
    init_db(app)

    @app.route('/')
    def index():
        return 'Librify is running'

    return app