"""WSGI entry point for HTTPS hosting."""
from pathlib import Path
import os
import sys

base = Path(__file__).resolve().parent
sys.path.insert(0, str(base))
os.environ.setdefault("LIBRARY_DATA", str(base.parent / "library-data"))
from app import app as application
application.config.update(SESSION_COOKIE_SECURE=True, SESSION_COOKIE_HTTPONLY=True)
if os.getenv("SESSION_SECRET"):
    application.config["SECRET_KEY"]=os.environ["SESSION_SECRET"]
