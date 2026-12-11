"""Application configuration for IntraSocial."""

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("INTRASOCIAL_DATA_DIR", BASE_DIR / "data"))
DB_PATH = Path(os.environ.get("INTRASOCIAL_DB_PATH", DATA_DIR / "intrasocial.db"))

API_HOST = os.environ.get("INTRASOCIAL_API_HOST", "0.0.0.0")
API_PORT = int(os.environ.get("INTRASOCIAL_API_PORT", "8000"))
UI_HOST = os.environ.get("INTRASOCIAL_UI_HOST", "0.0.0.0")
UI_PORT = int(os.environ.get("INTRASOCIAL_UI_PORT", "8501"))

API_BASE_URL = os.environ.get("INTRASOCIAL_API_URL", f"http://127.0.0.1:{API_PORT}")

TOKEN_SECRET = os.environ.get("INTRASOCIAL_TOKEN_SECRET", "intrasocial-lan-secret-change-in-prod")
TOKEN_TTL_SECONDS = int(os.environ.get("INTRASOCIAL_TOKEN_TTL", "86400"))

DEFAULT_FEED_BATCH_SIZE = 5
