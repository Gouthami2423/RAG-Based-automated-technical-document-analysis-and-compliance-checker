"""
=============================================================
  CONFIGURATION  —  backend/config.py
=============================================================
"""

import os
from pathlib import Path
from dotenv import load_dotenv

# Load .env file from the project root (two levels up from this file)
load_dotenv()

# ─────────────────────────────────────────────────────────────
# DIRECTORY PATHS
# ─────────────────────────────────────────────────────────────
BASE_DIR             = Path(__file__).parent.parent
UPLOAD_DIR           = BASE_DIR / "uploads"
EXTRACTED_DATA_DIR   = BASE_DIR / "extracted_data"
CHATS_DATA_DIR       = BASE_DIR / "chats_data"
REVISIONS_DIR        = BASE_DIR / "revisions"
REFERENCE_DOCS_DIR   = BASE_DIR / "reference_documents"
RESEARCH_PAPERS_DIR  = REFERENCE_DOCS_DIR / "research_papers"
TECHNICAL_DOCS_DIR   = REFERENCE_DOCS_DIR / "technical_documents"
CHROMA_DB_DIR        = BASE_DIR / "chroma_db"
FRONTEND_DIR         = BASE_DIR / "frontend"

# ─────────────────────────────────────────────────────────────
# CREATE REQUIRED DIRECTORIES ON STARTUP
# ─────────────────────────────────────────────────────────────
for _dir in [UPLOAD_DIR, EXTRACTED_DATA_DIR, CHATS_DATA_DIR, REVISIONS_DIR, RESEARCH_PAPERS_DIR, TECHNICAL_DOCS_DIR, CHROMA_DB_DIR]:
    _dir.mkdir(parents=True, exist_ok=True)

# ─────────────────────────────────────────────────────────────
# APPLICATION SETTINGS (read from .env, with defaults)
# ─────────────────────────────────────────────────────────────
APP_NAME            = os.getenv("APP_NAME", "DocuMind — Technical Document Intelligence")
APP_VERSION         = os.getenv("APP_VERSION", "1.1.0")
DEBUG               = os.getenv("DEBUG", "false").lower() == "true"

MAX_FILE_SIZE_MB    = int(os.getenv("MAX_FILE_SIZE_MB", "50"))
MAX_FILE_SIZE_BYTES = MAX_FILE_SIZE_MB * 1024 * 1024   # convert MB → bytes

ALLOWED_EXTENSIONS  = {".pdf", ".docx", ".txt", ".html", ".htm"}
ALLOWED_DOC_TYPES   = {"research_paper", "technical_document"}

# Future Local / Offline LLM Configuration (inactive in retrieval-only phase)
LOCAL_LLM_ENABLED   = False
LOCAL_LLM_PROVIDER  = os.getenv("LOCAL_LLM_PROVIDER", "none")
LOCAL_LLM_MODEL     = os.getenv("LOCAL_LLM_MODEL", "")
