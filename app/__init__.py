from flask import Flask
from app.config import Config

def create_app():
    app = Flask(__name__) # Name tells flask where to look for resources
    app.config.from_object(Config) # Load configuration from Config class
    @app.route('/')
    def index():
        return 'Librify is running'

    return app
