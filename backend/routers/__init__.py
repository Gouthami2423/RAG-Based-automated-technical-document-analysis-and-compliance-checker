# backend/routers/__init__.py
from backend.routers.documents import router as documents_router
from backend.routers.dashboard import router as dashboard_router
from backend.routers.chats import router as chats_router
from backend.routers.analysis import router as analysis_router

__all__ = ["documents_router", "dashboard_router", "chats_router", "analysis_router"]
