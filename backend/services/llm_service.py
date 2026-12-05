"""
Future Local / Offline LLM Interface for DOCUMIND.

This module intentionally contains NO external cloud LLM integrations
(Gemini, OpenAI, etc.) and NO active model calls. The active chatbot
operates strictly in retrieval-only mode using MiniLM embeddings and ChromaDB.

When integrating an offline/local LLM in a future phase, implement a concrete
subclass of ``LocalLLMProvider`` without changing the retrieval pipeline.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


class LocalLLMProvider:
    """
    Modular base interface for a future local/offline LLM backend
    (e.g., llama.cpp, Ollama, or vLLM running locally).

    Currently inactive by design: DOCUMIND operates in retrieval-only mode.
    """

    provider_name: str = "none"

    def is_available(self) -> bool:
        """Return whether a local LLM runtime is configured and ready."""
        return False

    def generate(
        self,
        prompt: str,
        context_chunks: Optional[List[Dict[str, Any]]] = None,
    ) -> str:
        """Generate text strictly from retrieved context chunks."""
        raise NotImplementedError(
            "Local LLM generation is disabled in retrieval-only mode."
        )


def get_llm_status() -> Dict[str, Any]:
    """Report current LLM readiness status for diagnostics and future extensions."""
    return {
        "mode": "retrieval_only",
        "external_llm_removed": True,
        "local_llm_enabled": False,
        "local_llm_provider": "none",
    }


def generate_rag_response(
    question: str,
    retrieved_chunks: List[Dict[str, Any]],
    mode: str = "retrieval_only",
) -> str:
    """
    Placeholder entry point preserved for future local/offline LLM integration.

    Active DOCUMIND chat requests do not invoke generative synthesis; they return
    verified MiniLM + ChromaDB retrieval evidence directly.
    """
    _ = (question, mode)
    if not retrieved_chunks:
        return "Insufficient evidence in the uploaded documents."

    logger.debug("LLM synthesis is disabled; returning retrieval-only notice.")
    return (
        "DOCUMIND is running in retrieval-only mode (MiniLM + ChromaDB). "
        "Review the retrieved document passages and citations directly."
    )
