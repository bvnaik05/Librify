import os
from datetime import timedelta


class Config:
    # Env override so production can rotate the key; the fallback keeps dev
    # sessions valid across restarts (a random key would log everyone out).
    SECRET_KEY = os.environ.get('SECRET_KEY', 'mysecretkey')
    DATABASE = 'librify.db'
    DEBUG = True

    # "Keep me signed in until I sign out": session.permanent is set at login,
    # and Flask refreshes the cookie on each request (SESSION_REFRESH_EACH_REQUEST
    # defaults to True), so this 400-day window rolls forward with every visit.
    PERMANENT_SESSION_LIFETIME = timedelta(days=400)
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = 'Lax'

    # Google Sign-In (OAuth). Create a Web client at
    # https://console.cloud.google.com/apis/credentials and set the env var;
    # the login page hides the Google button when this is empty.
    GOOGLE_CLIENT_ID = os.environ.get('GOOGLE_CLIENT_ID', '')

    # Static assets never change without a redeploy — let browsers cache them.
    SEND_FILE_MAX_AGE_DEFAULT = timedelta(days=7)
