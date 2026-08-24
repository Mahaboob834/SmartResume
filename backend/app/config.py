"""
Central configuration for the Smart Resume Screener backend.

All values can be overridden via environment variables (see .env.example).
"""
import os
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# --- Database -----------------------------------------------------------
DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{BASE_DIR}/resume_screener.db")

# --- File storage ---------------------------------------------------------
UPLOAD_DIR = os.getenv("UPLOAD_DIR", os.path.join(BASE_DIR, "..", "uploads"))
os.makedirs(UPLOAD_DIR, exist_ok=True)

# --- LLM configuration ------------------------------------------------
# If ANTHROPIC_API_KEY is not set, the matcher automatically falls back
# to a deterministic keyword-overlap scorer so the project still runs
# end-to-end (and is fully reviewable/demoable) without any API key.
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
LLM_MODEL = os.getenv("LLM_MODEL", "claude-sonnet-4-5")
LLM_ENABLED = bool(ANTHROPIC_API_KEY)
