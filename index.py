# Entry point for Vercel, which looks for a Flask `app` in index.py at the
# project root. Locally and on Render the app is started from backend/app.py.
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "backend"))

from app import app  # noqa: E402,F401
