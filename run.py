import os

from app import create_app
from app.config import Config

app = create_app()

if __name__ == '__main__':
    if Config.IS_PRODUCTION:
        # Production: serve with waitress (a real WSGI server). No debugger, no
        # reloader. Bind all interfaces so a reverse proxy can reach it; set PORT
        # in the environment to match your proxy/platform.
        from waitress import serve
        port = int(os.environ.get('PORT', 8080))
        print(f'Librify (production) on 0.0.0.0:{port} via waitress')
        serve(app, host='0.0.0.0', port=port, threads=8)
    else:
        # Dev: Flask's reloader + debugger. threaded=True so a long-running
        # request (e.g. an OCR bill scan) doesn't block every other request.
        app.run(debug=True, use_reloader=True, host='127.0.0.1', port=5000, threaded=True)
