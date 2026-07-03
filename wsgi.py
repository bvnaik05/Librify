"""WSGI entry point for production servers.

Point your process manager at this module's `app`, e.g.:
    gunicorn wsgi:app                 (Linux)
    waitress-serve --port=8080 wsgi:app   (cross-platform)

Ensure LIBRIFY_ENV=production and SECRET_KEY are set in the environment.
"""
from app import create_app

app = create_app()
