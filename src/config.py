"""Configuration loader for the Voice AI Agent project."""

from __future__ import annotations

import os
from pathlib import Path
from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
DB_DIR = ROOT_DIR / "db"
OUTPUTS_DIR = ROOT_DIR / "outputs"
TRACES_DIR = ROOT_DIR / "traces"
DOCS_DIR = ROOT_DIR / "docs"

OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
TRACES_DIR.mkdir(parents=True, exist_ok=True)
DOCS_DIR.mkdir(parents=True, exist_ok=True)

load_dotenv(ROOT_DIR / ".env")

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "").strip()
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY", "").strip()
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "auto").strip().lower()

LANGSMITH_TRACING = os.getenv("LANGSMITH_TRACING", "false").lower() == "true"
LANGSMITH_API_KEY = os.getenv("LANGSMITH_API_KEY", "").strip()
LANGSMITH_PROJECT = os.getenv("LANGSMITH_PROJECT", "voice-ai-repair-agent").strip()

DATABASE_URL = os.getenv("DATABASE_URL", "").strip()
MONGO_URI = os.getenv("MONGO_URI", "").strip()
MONGO_DB = os.getenv("MONGO_DB", "repair_agent").strip()

ENABLE_TTS = os.getenv("ENABLE_TTS", "false").lower() == "true"
ENABLE_STT = os.getenv("ENABLE_STT", "false").lower() == "true"
TTS_RATE = int(os.getenv("TTS_RATE", "170"))

SQLITE_FALLBACK_PATH = OUTPUTS_DIR / "local_repair_agent.sqlite3"
MONGO_FALLBACK_PATH = OUTPUTS_DIR / "mongo_call_logs.json"
FAQ_PATH = DATA_DIR / "faq_and_prices.md"
