#!/usr/bin/env python3
"""Thin entrypoint. Run:  python3 app.py

The Flask application and all routes live in gymtracker/app.py.
This launcher exists so the documented `python3 app.py` command keeps working.

While it runs, the Mac is kept awake even with the lid closed (keep_awake.py);
Ctrl-C stops the server and turns sleep back on. KEEP_AWAKE=0 python3 app.py
runs without it.
"""
from gymtracker.app import app, init_db
from keep_awake import keep_awake

if __name__ == '__main__':
    init_db()
    with keep_awake():
        app.run(host='0.0.0.0', port=5001, debug=True)
