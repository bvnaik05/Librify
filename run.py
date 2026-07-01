from app import create_app

app = create_app()

if __name__ == '__main__':
    # threaded=True so a long-running request (e.g. OCR bill scan) doesn't block
    # every other request — the single-threaded default froze the app mid-scan.
    app.run(debug=True, use_reloader=True, host='127.0.0.1', port=5000, threaded=True)
