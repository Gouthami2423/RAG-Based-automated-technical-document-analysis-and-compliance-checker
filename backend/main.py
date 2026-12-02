"""
=============================================================
  FASTAPI APPLICATION ENTRY POINT  —  backend/main.py
=============================================================

📚 WHAT IS FastAPI?
   FastAPI is a modern, high-performance Python web framework
   for building APIs. Key features:
     • Based on ASGI (Asynchronous Server Gateway Interface)
     • Automatic data validation via Pydantic
     • Auto-generated interactive docs at /docs (Swagger UI)
       and /redoc (ReDoc)
     • Native async/await support for high concurrency
     • Type hints drive validation, serialization, and docs

📚 WHAT IS ASGI?
   ASGI (Asynchronous Server Gateway Interface) is the modern
   successor to WSGI. It allows Python web apps to handle:
     • Multiple concurrent requests (async)
     • WebSockets (persistent connections)
     • Long-lived streaming responses
   Uvicorn is the ASGI server that runs your FastAPI app.

📚 WHAT IS CORS?
   CORS = Cross-Origin Resource Sharing.
   Browsers block JavaScript from making HTTP requests to a
   different "origin" (protocol + domain + port) than the
   page's own origin. This is a security feature.

   Example: Your frontend at http://localhost:5500 wants to
   call your API at http://localhost:8000. The browser sees
   a different port → different origin → blocks the request.

   Solution: The API server sends special HTTP headers telling
   the browser "it's OK, I allow requests from that origin."
   CORSMiddleware adds these headers automatically.


📚 WHAT IS MIDDLEWARE?
   Middleware is code that runs BEFORE every request reaches
   your endpoint (or AFTER every response leaves it). Think of
   it as a pipeline filter. CORSMiddleware intercepts every
   incoming request to add the right headers.

📚 WHAT IS StaticFiles?
   StaticFiles is a FastAPI/Starlette feature that serves files
   from a directory over HTTP. When mounted at "/app", any file
   in the frontend/ directory becomes directly accessible:
     frontend/index.html   → http://localhost:8000/app/index.html
     frontend/style.css    → http://localhost:8000/app/style.css
     frontend/script.js    → http://localhost:8000/app/script.js
   This lets you ship the frontend and backend as one server.

📚 STARTUP EVENTS (lifespan):
   FastAPI supports a lifespan context manager to run code on
   startup and shutdown. We use it to log important config info
   when the server starts, so developers can confirm the right
   directories and settings are active.

📚 VIVA QUESTION: "What is the difference between uvicorn and
   FastAPI?"
   FastAPI is the web FRAMEWORK — it defines routes and handles
   requests in Python code. Uvicorn is the ASGI SERVER — it
   listens for HTTP connections, calls the FastAPI app for each
   request, and sends back the response. FastAPI alone cannot
   receive HTTP requests; it needs uvicorn (or similar) to run.

📚 TO RUN THIS APP (from project root):
   uvicorn backend.main:app --reload --port 8000
     • backend.main  → Python module path
     • app           → the FastAPI instance inside that module
     • --reload      → auto-restart on file changes (dev only)
=============================================================
"""

import logging
import sys
from contextlib import asynccontextmanager
from pathlib import Path

# Allow running directly via `python backend/main.py` (Run Python File button)
_ROOT_DIR = str(Path(__file__).resolve().parent.parent)
if _ROOT_DIR not in sys.path:
    sys.path.insert(0, _ROOT_DIR)

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from backend.config import (
    APP_NAME,
    APP_VERSION,
    EXTRACTED_DATA_DIR,
    FRONTEND_DIR,
    UPLOAD_DIR,
)
from backend.routers import (
    analysis_router,
    chats_router,
    dashboard_router,
    documents_router,
)

# ─────────────────────────────────────────────────────────────
# LOGGING CONFIGURATION
# Sets up Python's built-in logging system.
# format  — each log line shows: timestamp | level | logger | message
# level   — INFO means we see INFO, WARNING, ERROR but not DEBUG
# ─────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────
# LIFESPAN — startup / shutdown logic
# asynccontextmanager turns a generator function into a context
# manager that FastAPI calls on startup (before yield) and on
# shutdown (after yield).
# ─────────────────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Application lifespan handler.

    Code before `yield` runs at startup.
    Code after `yield` runs at shutdown.

    📚 WHY USE LIFESPAN INSTEAD OF @app.on_event("startup")?
       The lifespan approach is the modern FastAPI way (v0.95+).
       It uses a single async context manager instead of two
       separate event handlers, making startup/shutdown logic
       easier to read and maintain.
    """
    # ── STARTUP ───────────────────────────────────────────────
    logger.info("=" * 60)
    logger.info(f"  {APP_NAME}  v{APP_VERSION}")
    logger.info("  DocuMind — Technical Document Intelligence API")
    logger.info("=" * 60)
    logger.info(f"  Upload directory  : {UPLOAD_DIR}")
    logger.info(f"  Extracted data    : {EXTRACTED_DATA_DIR}")
    logger.info(f"  Frontend dir      : {FRONTEND_DIR}")
    logger.info(f"  Swagger UI        : http://127.0.0.1:8000/docs")
    logger.info(f"  Frontend app      : http://127.0.0.1:8000/app/index.html")
    logger.info("=" * 60)

    yield  # ← app runs here

    # ── SHUTDOWN ──────────────────────────────────────────────
    logger.info("DocuMind API is shutting down. Goodbye!")


# ─────────────────────────────────────────────────────────────
# FASTAPI APPLICATION INSTANCE
# ─────────────────────────────────────────────────────────────
app = FastAPI(
    title="DocuMind — Technical Document Intelligence API",
    description=(
        "A PDF Research & Document Management Platform. "
        "Upload PDF documents, extract text page-by-page, "
        "and query document content through a RESTful API."
    ),
    version=APP_VERSION,
    docs_url="/docs",        # Swagger UI
    redoc_url="/redoc",      # ReDoc UI
    lifespan=lifespan,
)


# ─────────────────────────────────────────────────────────────
# CORS MIDDLEWARE
# Must be added before routers so it wraps all routes.
# allow_origins      — which frontend URLs are trusted
# allow_credentials  — allow cookies in cross-origin requests
# allow_methods      — which HTTP methods are allowed
# allow_headers      — which request headers are allowed
# ─────────────────────────────────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5500",
        "http://127.0.0.1:5500",
        "http://localhost:8000",
        "http://127.0.0.1:8000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def disable_static_app_cache(request, call_next):
    """Ensure updated frontend HTML/JS/CSS files are always loaded fresh without browser cache staleness."""
    response = await call_next(request)
    if request.url.path.startswith("/app"):
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        response.headers["Pragma"] = "no-cache"
    return response


# ─────────────────────────────────────────────────────────────
# STATIC FILES — serve the frontend
# StaticFiles scans the given directory and serves any file
# found there under the mounted path.
#
# mount path: /app
# directory:  ../frontend  (relative to project root)
# name:       "frontend"   (internal name for url_path_for())
#
# Example mappings:
#   frontend/index.html  → GET /app/index.html
#   frontend/style.css   → GET /app/style.css
# ─────────────────────────────────────────────────────────────
app.mount(
    "/app",
    StaticFiles(directory=str(FRONTEND_DIR), html=True),
    name="frontend",
)


# ─────────────────────────────────────────────────────────────
# ROOT REDIRECT
# Visiting the bare root "/" redirects the browser to the
# frontend's index page.
# RedirectResponse returns HTTP 307 (Temporary Redirect).
# ─────────────────────────────────────────────────────────────

@app.get("/", include_in_schema=False)
def root_redirect():
    """
    Redirect root URL to the frontend application.

    📚 WHY include_in_schema=False?
       This endpoint is a utility redirect, not a real API
       endpoint. Hiding it from /docs keeps the Swagger UI
       clean, showing only the meaningful API endpoints.
    """
    return RedirectResponse(url="/app/index.html")


# ─────────────────────────────────────────────────────────────
# API ROUTERS
# Both routers are mounted under /api.
# documents_router has its own prefix /documents, so its full
# paths become /api/documents/...
# dashboard_router has no extra prefix, so it handles:
#   /api/dashboard/stats
#   /api/health
# ─────────────────────────────────────────────────────────────
app.include_router(documents_router, prefix="/api")
app.include_router(dashboard_router, prefix="/api")
app.include_router(chats_router, prefix="/api")
app.include_router(analysis_router, prefix="/api")

# Convenience alias for testing without /api prefix
from backend.routers.chats import retrieval_test_endpoint
app.post("/retrieval/test", include_in_schema=False)(retrieval_test_endpoint)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("backend.main:app", host="127.0.0.1", port=8000, reload=True)
