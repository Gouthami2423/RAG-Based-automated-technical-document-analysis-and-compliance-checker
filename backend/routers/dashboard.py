"""
=============================================================
  DASHBOARD ROUTER  —  backend/routers/dashboard.py
=============================================================

📚 WHY HAVE A SEPARATE DASHBOARD ROUTER?
   The dashboard endpoints are logically separate from document
   CRUD (Create, Read, Update, Delete) operations. By putting
   them in their own file, we follow the Single Responsibility
   Principle — each file has one clear purpose.

📚 WHAT IS A HEALTH CHECK?
   Every production API should have a /health endpoint.
   It tells monitoring tools and load balancers:
     "Yes, I'm alive and running."
   CI/CD pipelines call /health after deployment to confirm
   the new version started correctly.

📚 WHAT ARE AGGREGATE STATISTICS?
   Statistics aggregate (combine/summarise) data from many
   records into summary numbers. Our /stats endpoint reads
   all JSON files and counts:
     - Total documents
     - Documents by type
     - Total pages and words across all documents
   These numbers power the dashboard cards.
=============================================================
"""

import logging
from datetime import datetime, timezone

from fastapi import APIRouter

from backend.config import APP_NAME, APP_VERSION
from backend.models.schemas import HealthResponse, StatsResponse
from backend.services.pdf_service import compute_stats, load_all_documents

logger = logging.getLogger(__name__)

router = APIRouter()


# ─────────────────────────────────────────────────────────────
# ENDPOINT: Health check
# GET /api/health
# ─────────────────────────────────────────────────────────────
@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Application health check",
)
async def health_check():
    """
    Return the current health status of the API.

    This endpoint:
      - Returns immediately (no heavy computation)
      - Reports total document count
      - Provides current server timestamp in UTC ISO 8601 format
    """
    all_docs = load_all_documents()
    timestamp = datetime.now(timezone.utc).isoformat()

    logger.debug(f"Health check at {timestamp}")

    return HealthResponse(
        status="healthy",
        app_name=APP_NAME,
        version=APP_VERSION,
        timestamp=timestamp,
        total_documents=len(all_docs),
    )


# ─────────────────────────────────────────────────────────────
# ENDPOINT: Dashboard statistics
# GET /api/dashboard/stats
# ─────────────────────────────────────────────────────────────
@router.get(
    "/dashboard/stats",
    response_model=StatsResponse,
    summary="Aggregate document statistics for the dashboard",
)
async def get_dashboard_stats():
    """
    Compute and return aggregate statistics across all documents.

    Returns:
        StatsResponse with:
          - total_documents: count of all documents
          - research_papers: count of research_paper type
          - technical_documents: count of technical_document type
          - processed_documents: count with status='processed'
          - total_pages_extracted: sum of all pages
          - total_words_extracted: sum of all word counts
    """
    stats = compute_stats()
    logger.debug(f"Dashboard stats: {stats}")
    return StatsResponse(**stats)
