"""
=============================================================
  CHATS ROUTER  —  backend/routers/chats.py
=============================================================
Handles ChatGPT-style conversation persistence & BM25 retrieval:
  - POST /api/chats                     (Create new conversation)
  - GET  /api/chats                     (List all conversations)
  - GET  /api/chats/{id}                (Get conversation detail)
  - POST /api/chats/{id}/messages       (Send question & get evidence)
  - PATCH /api/chats/{id}               (Rename conversation)
  - DELETE /api/chats/{id}              (Delete conversation)
  - POST /api/chats/retrieve            (Ad-hoc passage retrieval)
=============================================================
"""

import logging
from fastapi import APIRouter, HTTPException, status

from backend.models.schemas import (
    ChatMessage,
    ConversationDetail,
    ConversationSummary,
    CreateConversationRequest,
    QueryEvidenceRequest,
    RenameConversationRequest,
    RetrievedEvidence,
    SendMessageRequest,
)
from backend.services.chat_service import (
    add_message_to_conversation,
    create_conversation,
    delete_conversation,
    list_conversations,
    load_conversation,
    rename_conversation,
    retrieve_evidence,
)

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post(
    "/chats",
    response_model=ConversationDetail,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new chat conversation",
)
async def create_chat_endpoint(req: CreateConversationRequest):
    """Create a new conversation session."""
    conv = create_conversation(title=req.title, document_id=req.document_id)
    return conv


@router.get(
    "/chats",
    response_model=list[ConversationSummary],
    summary="List all conversations for sidebar history",
)
async def list_chats_endpoint():
    """Return all conversations ordered newest first."""
    return list_conversations()


@router.get(
    "/chats/{chat_id}",
    response_model=ConversationDetail,
    summary="Get conversation detail with messages",
)
async def get_chat_endpoint(chat_id: str):
    """Load conversation messages and history."""
    conv = load_conversation(chat_id)
    if not conv:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Conversation '{chat_id}' not found.",
        )
    return conv


@router.post(
    "/chats/{chat_id}/messages",
    response_model=ChatMessage,
    summary="Send a message and retrieve real document evidence",
)
async def send_message_endpoint(chat_id: str, req: SendMessageRequest):
    """
    Append user message, retrieve real page passages with citations,
    and return the assistant response.
    """
    if not req.content or not req.content.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Message content cannot be empty.",
        )

    _, assistant_msg = add_message_to_conversation(
        conv_id=chat_id,
        user_query=req.content.strip(),
        document_id=req.document_id
    )
    return assistant_msg


@router.patch(
    "/chats/{chat_id}",
    response_model=ConversationDetail,
    summary="Rename conversation",
)
async def rename_chat_endpoint(chat_id: str, req: RenameConversationRequest):
    """Rename a conversation title."""
    if not req.title or not req.title.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Title cannot be empty.",
        )
    conv = rename_conversation(chat_id, req.title.strip())
    if not conv:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Conversation '{chat_id}' not found.",
        )
    return conv


@router.delete(
    "/chats/{chat_id}",
    status_code=status.HTTP_200_OK,
    summary="Delete conversation",
)
async def delete_chat_endpoint(chat_id: str):
    """Delete a conversation from persistent storage."""
    success = delete_conversation(chat_id)
    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Conversation '{chat_id}' not found.",
        )
    return {"success": True, "message": "Conversation deleted."}


@router.post(
    "/chats/retrieve",
    response_model=list[RetrievedEvidence],
    summary="Ad-hoc passage retrieval from documents",
)
async def retrieve_passages_endpoint(req: QueryEvidenceRequest):
    """Search extracted PDF text for evidence without saving a message."""
    return retrieve_evidence(req.query, document_id=req.document_id, max_results=req.max_results)
