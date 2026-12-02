"""
=============================================================
  CHAT SERVICE  —  backend/services/chat_service.py
=============================================================
Provides:
  - BM25 / TF-IDF information retrieval across extracted PDF text
  - Persistent JSON conversation storage in chats_data/
  - Conversation CRUD: create, list, load, message exchange, rename, delete
=============================================================
"""

import json
import logging
import math
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path

from backend.config import CHATS_DATA_DIR
from backend.models.schemas import (
    ChatMessage,
    ConversationDetail,
    ConversationSummary,
    RetrievedEvidence,
)
from backend.services.chroma_service import get_document_chunk_count, get_uploaded_collection, query_chroma
from backend.services.pdf_service import load_all_documents, load_document

logger = logging.getLogger(__name__)

# Basic English stopwords
STOPWORDS = {
    "a", "about", "above", "after", "again", "against", "all", "am", "an", "and",
    "any", "are", "aren't", "as", "at", "be", "because", "been", "before", "being",
    "below", "between", "both", "but", "by", "can't", "cannot", "could", "couldn't",
    "did", "didn't", "do", "does", "doesn't", "doing", "don't", "down", "during",
    "each", "few", "for", "from", "further", "had", "hadn't", "has", "hasn't",
    "have", "haven't", "having", "he", "he'd", "he'll", "he's", "her", "here",
    "here's", "hers", "herself", "him", "himself", "his", "how", "how's", "i",
    "i'd", "i'll", "i'm", "i've", "if", "in", "into", "is", "isn't", "it", "it's",
    "its", "itself", "let's", "me", "more", "most", "mustn't", "my", "myself",
    "no", "nor", "not", "of", "off", "on", "once", "only", "or", "other", "ought",
    "our", "ours", "ourselves", "out", "over", "own", "same", "shan't", "she",
    "she'd", "she'll", "she's", "should", "shouldn't", "so", "some", "such",
    "than", "that", "that's", "the", "their", "theirs", "them", "themselves",
    "then", "there", "there's", "these", "they", "they'd", "they'll", "they're",
    "they've", "this", "those", "through", "to", "too", "under", "until", "up",
    "very", "was", "wasn't", "we", "we'd", "we'll", "we're", "we've", "were",
    "weren't", "what", "what's", "when", "when's", "where", "where's", "which",
    "while", "who", "who's", "whom", "why", "why's", "with", "won't", "would",
    "wouldn't", "you", "you'd", "you'll", "you're", "you've", "your", "yours",
    "yourself", "yourselves"
}


def tokenize(text: str) -> list[str]:
    """Tokenize and normalize text into keywords."""
    words = re.findall(r"\b[a-zA-Z0-9_\-\.]{2,}\b", text.lower())
    return [w for w in words if w not in STOPWORDS]


def retrieve_evidence(query: str, document_id: str | None = None, max_results: int = 4) -> list[RetrievedEvidence]:
    """
    Search extracted text using primary ChromaDB dense semantic vector retrieval
    (384-dimensional all-MiniLM-L6-v2 ONNX embeddings) with section-aware filtering.
    Falls back to BM25 only if ChromaDB has not yet been indexed for the document.
    """
    query_tokens = tokenize(query)
    if not query_tokens:
        return []

    combined_results: list[RetrievedEvidence] = []
    seen_snippets = set()

    # 1. Primary: ChromaDB Dense Semantic Vector Retrieval (with section-type filtering)
    try:
        chroma_res = query_chroma(query, doc_id=document_id, top_k=max_results)
        for item in chroma_res:
            snip = item["text"].strip()
            key = snip[:100].lower()
            score = float(item.get("relevance_score", 0.0))
            if key not in seen_snippets and score >= 0.20:
                seen_snippets.add(key)
                combined_results.append(RetrievedEvidence(
                    document_id=item["doc_id"],
                    document_title=item["doc_title"],
                    page_number=item["page_number"],
                    section_heading=item.get("section_heading", "General"),
                    section_type=item.get("section_type", "body"),
                    chunk_id=item.get("chunk_id", ""),
                    text_snippet=snip,
                    score=score,
                ))
    except Exception as exc:
        logger.warning(f"ChromaDB retrieval error: {exc}")

    # If ChromaDB returned high-quality semantic evidence, return immediately
    if combined_results:
        combined_results.sort(key=lambda x: x.score, reverse=True)
        return combined_results[:max_results]

    # 2. Fallback: BM25 term weighting ONLY when ChromaDB has 0 indexed chunks for the requested scope
    has_indexed_vectors = (
        get_document_chunk_count(document_id) > 0
        if document_id
        else get_uploaded_collection().count() > 0
    )
    if has_indexed_vectors:
        return []

    target_docs = []
    if document_id:
        doc = load_document(document_id)
        if doc:
            target_docs.append(doc)
    else:
        summaries = load_all_documents()
        for s in summaries:
            d = load_document(s.id)
            if d:
                target_docs.append(d)

    if target_docs:
        # Check if query is explicitly asking for bibliography
        q_lower = query.lower()
        is_asking_references = any(k in q_lower for k in ["reference", "bibliography", "cite", "who wrote", "author"])

        passages = []
        for doc in target_docs:
            for page in doc.pages:
                if not page.has_text or not page.text.strip():
                    continue
                # If page is references page and query is not asking for references, skip
                is_ref_page = any(kw in page.text.lower()[:300] for kw in ["references\n", "bibliography\n"])
                if is_ref_page and not is_asking_references:
                    continue

                paras = [p.strip() for p in page.text.split("\n\n") if len(p.strip()) > 30]
                if not paras:
                    paras = [page.text.strip()]

                for para in paras:
                    if not is_asking_references and re.match(r"^\[\d+\]", para):
                        continue
                    passages.append({
                        "doc_id": doc.id,
                        "doc_title": doc.original_filename,
                        "page_number": page.page_number,
                        "text": para,
                        "tokens": tokenize(para),
                    })

        if passages:
            N = len(passages)
            avgdl = sum(len(p["tokens"]) for p in passages) / N if N > 0 else 1.0
            k1 = 1.5
            b = 0.75

            df = {}
            for qt in query_tokens:
                df[qt] = sum(1 for p in passages if qt in p["tokens"])

            scored_passages = []
            for p in passages:
                p_len = len(p["tokens"])
                if p_len == 0:
                    continue
                score = 0.0
                p_token_counts = {}
                for t in p["tokens"]:
                    p_token_counts[t] = p_token_counts.get(t, 0) + 1

                matched_non_numeric = 0
                for qt in query_tokens:
                    if qt not in df or df[qt] == 0:
                        continue
                    idf = math.log((N - df[qt] + 0.5) / (df[qt] + 0.5) + 1.0)
                    tf = p_token_counts.get(qt, 0)
                    if tf > 0:
                        numerator = tf * (k1 + 1)
                        denominator = tf + k1 * (1 - b + b * (p_len / avgdl))
                        score += idf * (numerator / denominator)
                        if not qt.isdigit():
                            matched_non_numeric += 1

                # Require at least one substantial keyword match (not just pure digits like "11")
                if score > 0.05 and matched_non_numeric > 0:
                    normalized_score = min(0.85, round(score / 5.0, 3))
                    scored_passages.append((normalized_score, p))

            scored_passages.sort(key=lambda x: x[0], reverse=True)

            for score, p in scored_passages:
                snip = p["text"].strip()
                key = snip[:100].lower()
                if key not in seen_snippets:
                    seen_snippets.add(key)
                    combined_results.append(RetrievedEvidence(
                        document_id=p["doc_id"],
                        document_title=p["doc_title"],
                        page_number=p["page_number"],
                        section_heading="Document Body",
                        section_type="body",
                        chunk_id=f"bm25_{p['doc_id']}_p{p['page_number']}",
                        text_snippet=snip,
                        score=score,
                    ))
                if len(combined_results) >= max_results:
                    break

    combined_results.sort(key=lambda x: x.score, reverse=True)
    return combined_results[:max_results]


# ─────────────────────────────────────────────────────────────
# CONVERSATION STORAGE & MANAGEMENT
# ─────────────────────────────────────────────────────────────

def create_conversation(title: str | None = None, document_id: str | None = None) -> ConversationDetail:
    """Create a new conversation session."""
    conv_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc).isoformat()
    
    doc_title = None
    if document_id:
        doc = load_document(document_id)
        if doc:
            doc_title = doc.original_filename

    conv = ConversationDetail(
        id=conv_id,
        title=title or "New Conversation",
        created_at=now,
        updated_at=now,
        document_id=document_id,
        document_title=doc_title,
        messages=[]
    )

    save_conversation(conv)
    return conv


def save_conversation(conv: ConversationDetail) -> None:
    """Save conversation to chats_data/{id}.json"""
    path = CHATS_DATA_DIR / f"{conv.id}.json"
    with open(path, "w", encoding="utf-8") as f:
        json.dump(conv.model_dump(), f, ensure_ascii=False, indent=2)


def load_conversation(conv_id: str) -> ConversationDetail | None:
    """Load conversation from chats_data/{id}.json"""
    path = CHATS_DATA_DIR / f"{conv_id}.json"
    if not path.exists():
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return ConversationDetail(**data)
    except Exception as exc:
        logger.error(f"Error loading conversation {conv_id}: {exc}")
        return None


def list_conversations() -> list[ConversationSummary]:
    """List all saved conversations, sorted newest first."""
    summaries = []
    for f in CHATS_DATA_DIR.glob("*.json"):
        try:
            with open(f, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            summaries.append(ConversationSummary(
                id=data["id"],
                title=data.get("title", "Untitled Chat"),
                created_at=data["created_at"],
                updated_at=data.get("updated_at", data["created_at"]),
                document_id=data.get("document_id"),
                document_title=data.get("document_title"),
                message_count=len(data.get("messages", [])),
            ))
        except Exception as exc:
            logger.error(f"Error reading chat file {f.name}: {exc}")

    summaries.sort(key=lambda c: c.updated_at, reverse=True)
    return summaries


def add_message_to_conversation(
    conv_id: str,
    user_query: str,
    document_id: str | None = None
) -> tuple[ChatMessage, ChatMessage]:
    """
    Append user query, retrieve real document evidence, append assistant response,
    and persist conversation.
    """
    conv = load_conversation(conv_id)
    if not conv:
        conv = create_conversation(document_id=document_id)

    # Use specified document_id or fall back to conversation's pinned document
    active_doc_id = document_id or conv.document_id
    doc_title = None
    if active_doc_id:
        doc = load_document(active_doc_id)
        if doc:
            doc_title = doc.original_filename
            conv.document_id = active_doc_id
            conv.document_title = doc_title

    now = datetime.now(timezone.utc).isoformat()

    # 1. User message
    user_msg = ChatMessage(
        id=str(uuid.uuid4()),
        role="user",
        content=user_query,
        timestamp=now,
        document_id=active_doc_id,
        document_title=doc_title,
        evidence=[]
    )
    conv.messages.append(user_msg)

    # Update auto-title if first message
    if len(conv.messages) == 1 or conv.title in ("New Conversation", "Untitled Chat"):
        clean_title = user_query.strip().replace("\n", " ")
        conv.title = clean_title[:45] + ("..." if len(clean_title) > 45 else "")

    # 2. Retrieve evidence from actual indexed text / ChromaDB
    evidence = retrieve_evidence(user_query, document_id=active_doc_id, max_results=4)

    # 3. Direct Grounded Retrieval Response (Week 3 RAG Foundation - No LLM Synthesis)
    # Filter by relevance score threshold (>= 0.20)
    filtered_evidence = [e for e in evidence if e.score >= 0.20]

    if not filtered_evidence:
        assistant_content = (
            "**Insufficient evidence in the uploaded documents.**\n\n"
            "No relevant technical passage matching your query was found in the indexed document(s) "
            "with a similarity score meeting the relevance threshold (>= 0.20)."
        )
    else:
        # Build structured, cited answer directly from verified retrieved passages
        top = filtered_evidence[0]
        header = f"### Retrieved Technical Evidence\n\n"
        passages_text = []
        for i, ev in enumerate(filtered_evidence, 1):
            passages_text.append(
                f"**Passage {i}** — *{ev.document_title}* [Page {ev.page_number}, Section: `{ev.section_heading}`] "
                f"(Relevance Score: {ev.score:.3f}):\n"
                f"> \"{ev.text_snippet}\""
            )
        assistant_content = header + "\n\n".join(passages_text)

    assistant_msg = ChatMessage(
        id=str(uuid.uuid4()),
        role="assistant",
        content=assistant_content,
        timestamp=datetime.now(timezone.utc).isoformat(),
        evidence=filtered_evidence,
        document_id=active_doc_id,
        document_title=doc_title,
    )
    conv.messages.append(assistant_msg)
    conv.updated_at = assistant_msg.timestamp

    save_conversation(conv)
    return user_msg, assistant_msg


def rename_conversation(conv_id: str, new_title: str) -> ConversationDetail | None:
    """Rename a conversation."""
    conv = load_conversation(conv_id)
    if not conv:
        return None
    conv.title = new_title.strip()
    conv.updated_at = datetime.now(timezone.utc).isoformat()
    save_conversation(conv)
    return conv


def delete_conversation(conv_id: str) -> bool:
    """Delete conversation JSON file."""
    path = CHATS_DATA_DIR / f"{conv_id}.json"
    if path.exists():
        path.unlink()
        return True
    return False
