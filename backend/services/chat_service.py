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


_META_QUERY_TOKENS = {
    "document", "documents", "paper", "papers", "methodology", "method", "methods",
    "findings", "finding", "result", "results", "architecture", "summary", "summarize",
    "overview", "purpose", "objective", "objectives", "limitation", "limitations",
    "conclusion", "abstract", "approach", "explain", "describe", "detail", "details",
    "main", "key", "component", "components", "system", "technical", "section", "page",
    "what", "does", "say", "about",
    "compliance", "issue", "issues", "problem", "problems", "gap", "gaps",
    "found", "detected", "check", "audit", "standard", "standards", "requirement", "requirements", "evidence",
}


def tokenize(text: str) -> list[str]:
    """Tokenize and normalize text into keywords."""
    words = re.findall(r"\b[a-zA-Z0-9_\-\.]{2,}\b", text.lower())
    return [w for w in words if w not in STOPWORDS]


def _count_token_hits(tokens: list[str], snip_lower: str) -> int:
    """Count exact or morphological 5-char stem matches for content tokens."""
    hits = 0
    for tok in tokens:
        if tok.isdigit():
            continue
        if re.search(r"\b" + re.escape(tok) + r"\b", snip_lower):
            hits += 1
        elif len(tok) >= 5 and re.search(r"\b" + re.escape(tok[:5]), snip_lower):
            hits += 1
    return hits


def retrieve_evidence(query: str, document_id: str | None = None, max_results: int = 4) -> list[RetrievedEvidence]:
    """
    Search extracted text using primary ChromaDB dense semantic vector retrieval
    (384-dimensional all-MiniLM-L6-v2 ONNX embeddings) with section-aware filtering.
    Strictly enforces `document_id` filtering when provided and suppresses cross-corpus
    unrelated matches (e.g. citation grids or weak similarity without topical overlap).
    Falls back to BM25 only if ChromaDB has not yet been indexed for the document.
    """
    query_tokens = tokenize(query)
    if not query_tokens:
        return []

    specific_tokens = [qt for qt in query_tokens if qt not in _META_QUERY_TOKENS and len(qt) >= 3 and not qt.isdigit()]
    is_meta_overview = len(specific_tokens) == 0

    combined_results: list[RetrievedEvidence] = []
    seen_chunk_ids: set[str] = set()
    seen_snippets: set[str] = set()

    # 1. Primary: ChromaDB Dense Semantic Vector Retrieval (with strict doc_id & section-type filtering)
    try:
        chroma_res = query_chroma(query, doc_id=document_id, top_k=max_results)
        for item in chroma_res:
            if document_id and item.get("doc_id") != document_id:
                continue
            snip = item["text"].strip()
            chunk_id = item.get("chunk_id", "")
            key = snip[:150].lower()
            score = float(item.get("relevance_score", 0.0))
            base_sim = float(item.get("base_similarity", score))
            snip_lower = snip.lower()
            term_hits = _count_token_hits(query_tokens, snip_lower)
            specific_hits = _count_token_hits(specific_tokens, snip_lower) if specific_tokens else term_hits

            if document_id:
                if is_meta_overview:
                    qualifies = score >= 0.24 and base_sim >= 0.16
                else:
                    qualifies = (
                        (score >= 0.22 and specific_hits >= 1)
                        or (score >= 0.26 and term_hits >= 1 and base_sim >= 0.22)
                        or (base_sim >= 0.36 and score >= 0.36)
                    )
            else:
                # Stricter gating across the full corpus to avoid unrelated citation/footer false positives
                if is_meta_overview:
                    qualifies = score >= 0.28 and base_sim >= 0.22 and len(snip.split()) >= 15
                else:
                    qualifies = (
                        (specific_hits >= 2 and score >= 0.24)
                        or (specific_hits >= 1 and base_sim >= 0.26 and score >= 0.26)
                        or (base_sim >= 0.44 and score >= 0.44)
                    )

            if qualifies and (not chunk_id or chunk_id not in seen_chunk_ids) and key not in seen_snippets:
                if chunk_id:
                    seen_chunk_ids.add(chunk_id)
                seen_snippets.add(key)
                combined_results.append(RetrievedEvidence(
                    document_id=item["doc_id"],
                    document_title=item["doc_title"],
                    page_number=item["page_number"],
                    section_heading=item.get("section_heading", "General"),
                    section_type=item.get("section_type", "body"),
                    chunk_id=chunk_id,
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


def _match_uploaded_doc_in_query(user_query: str, exclude_id: str | None = None):
    """Match an explicitly named uploaded document from the user's query if present."""
    q_low = user_query.lower()
    best = None
    best_len = 0
    for d in load_all_documents():
        if exclude_id and d.id == exclude_id:
            continue
        stem = Path(d.original_filename).stem.lower()
        clean_tokens = [tok for tok in re.split(r"[_\.\-\s]+", stem) if len(tok) >= 3]
        if d.original_filename.lower() in q_low or stem in q_low:
            if len(stem) > best_len:
                best = d
                best_len = len(stem)
        elif clean_tokens:
            hits = sum(1 for tok in clean_tokens if re.search(r"\b" + re.escape(tok) + r"\b", q_low))
            if hits >= min(2, len(clean_tokens)) and hits > best_len:
                best = d
                best_len = hits
    return best


def _extract_inline_checklist_from_query(user_query: str) -> str | None:
    """Detect inline numbered/bulleted checklist or normative clauses pasted into chat."""
    lines = [ln.strip() for ln in user_query.splitlines() if ln.strip()]
    numbered = [ln for ln in lines if re.match(r"^(?:\d+[.\)]|[-•\*]|(?:REQ|FR|NFR|CHK)[-_ ]?\d+)", ln, re.IGNORECASE)]
    if len(numbered) >= 1 and len(numbered[0].split()) >= 4:
        return "\n".join(numbered)
    m = re.search(r"(?:requirements?|checklist|criteria)\s*:\s*(.+)$", user_query, re.IGNORECASE | re.DOTALL)
    if m and len(m.group(1).split()) >= 5:
        return m.group(1).strip()
    return None


def classify_chat_intent(user_query: str) -> str:
    """
    Distinguish between:
      - 'compliance_issues_query': asking which compliance issues/gaps/violations were found in a document
      - 'analysis_issues_query': asking which technical issues/missing info/recommendations were detected
      - 'compliance_check': asking whether a document complies with an explicit standard/checklist
      - 'standard_query': asking what a standard/policy says or requires
      - 'document_qa': general Q&A on uploaded document(s)
    """
    q_low = user_query.lower().strip()

    if re.search(
        r"\b(?:what|which|list|show|summarize)\b.*\bcompliance\s+(?:issues?|gaps?|findings?|problems?|failures?|violations?|results?)\b"
        r"|\bcompliance\s+(?:issues?|gaps?|problems?|failures?)\s+(?:found|detected|identified)\b"
        r"|\b(?:non[\- ]?compliant)\s+(?:items?|requirements?|issues?)\b",
        q_low,
    ):
        return "compliance_issues_query"

    if re.search(
        r"\b(?:what|which|list|show|summarize)\b.*\b(?:technical\s+issues?|missing\s+(?:info|information|sections?|areas?)|gaps?|recommendations?)\b"
        r"|\b(?:technical\s+issues?|gaps?|missing\s+information)\s+(?:found|detected|identified)\b",
        q_low,
    ):
        return "analysis_issues_query"

    compliance_patterns = [
        r"\bcomply\s+with\b",
        r"\bcompliant\s+(?:with|against|to)\b",
        r"\bcompliance\s+(?:check|audit|assessment|against)\b",
        r"\bcheck\s+(?:whether|if)?\s*.*\bcompl",
        r"\bverify\s+.*\bagainst\b",
        r"\bevaluate\s+(?:compliance|against)\b",
        r"\baudit\s+.*\bagainst\b",
        r"\bcheck\s+compliance\b",
        r"\bdoes\s+this\s+(?:document|srs|spec|system|paper)\s+(?:satisfy|meet|comply)\b",
    ]
    if any(re.search(pat, q_low) for pat in compliance_patterns):
        return "compliance_check"

    standard_patterns = [
        r"\bwhat\s+does\s+(?:the\s+|this\s+)?[a-z0-9\.\-\s]{2,45}?\b(?:standard|policy|guideline|nist|iso|hipaa|gdpr|soc\s*2|pci|ieee|owasp|checklist)\b.*\b(?:say|state|require|specify|cover)\b",
        r"\bwhat\s+(?:does|do)\s+(?:nist|iso|hipaa|gdpr|soc\s*2|pci[\- ]dss|ieee|owasp)\b",
        r"\baccording\s+to\s+(?:the\s+)?(?:standard|policy|nist|iso|hipaa|gdpr|soc\s*2|pci|ieee|owasp)\b",
        r"\bwhat\s+are\s+the\s+requirements\s+(?:of|in|under)\s+(?:the\s+)?[a-z0-9\.\-\s]{2,40}",
    ]
    if any(re.search(pat, q_low) for pat in standard_patterns):
        return "standard_query"

    return "document_qa"


def add_message_to_conversation(
    conv_id: str,
    user_query: str,
    document_id: str | None = None
) -> tuple[ChatMessage, ChatMessage]:
    """
    Append user query, classify intent (Document Q&A vs Standard Query vs On-Demand Compliance),
    retrieve grounded evidence from MiniLM + ChromaDB (never fabricating LLM responses),
    and persist conversation.
    """
    from backend.services.analysis_service import (
        analyze_technical_document,
        evaluate_on_demand_compliance,
        load_on_demand_compliance_report,
    )

    conv = load_conversation(conv_id)
    if not conv:
        conv = create_conversation(document_id=document_id)

    # Use explicit per-request document_id if provided, otherwise fall back cleanly to pinned document;
    # explicit "" clears any pinned document filter to search across all documents.
    active_doc_id = document_id if document_id is not None else conv.document_id
    if document_id == "":
        active_doc_id = None
        conv.document_id = None
        conv.document_title = None

    doc_title = None
    if active_doc_id:
        doc = load_document(active_doc_id)
        if doc:
            doc_title = doc.original_filename
            conv.document_id = active_doc_id
            conv.document_title = doc_title

    now = datetime.now(timezone.utc).isoformat()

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

    if len(conv.messages) == 1 or conv.title in ("New Conversation", "Untitled Chat"):
        clean_title = user_query.strip().replace("\n", " ")
        conv.title = clean_title[:45] + ("..." if len(clean_title) > 45 else "")

    intent = classify_chat_intent(user_query)
    filtered_evidence: list[RetrievedEvidence] = []
    assistant_content = ""

    if intent == "compliance_issues_query":
        target_id = active_doc_id
        comp_report = load_on_demand_compliance_report(target_id) if target_id else None
        if not target_id:
            # Check if any on-demand compliance report exists across uploaded docs
            reports = [r for d in load_all_documents() if (r := load_on_demand_compliance_report(d.id)) is not None]
            if not reports:
                assistant_content = (
                    "No on-demand compliance assessment has been run for the uploaded documents yet.\n\n"
                    "Click **Compliance Checker** (using **Method A: Enter Requirements** or **Method B: Upload Standard**) "
                    "to evaluate a target document first. DOCUMIND does not present arbitrary retrieved standard passages "
                    "as detected compliance issues."
                )
            else:
                comp_report = reports[0]
                target_id = comp_report.document_id
        elif not comp_report:
            assistant_content = (
                f"No compliance assessment has been run for **`{doc_title or target_id}`** yet.\n\n"
                "Click **Compliance Checker** (Method A: Enter Requirements, or Method B: Upload Standard) to run "
                "an assessment against explicit requirements first. Arbitrary standard passages will not be presented "
                "as identified compliance issues."
            )

        if not assistant_content and comp_report:
            issue_items = [
                it for it in comp_report.items
                if it.status in ("NON-COMPLIANT", "PARTIALLY COMPLIANT", "INCONCLUSIVE")
            ]
            if not issue_items:
                assistant_content = (
                    f"### Compliance Assessment Summary ({comp_report.document_title})\n\n"
                    f"No `NON-COMPLIANT`, `PARTIALLY COMPLIANT`, or `INCONCLUSIVE` requirements were recorded in the "
                    f"most recent on-demand compliance assessment against **{comp_report.standard_name}**.\n\n"
                    f"{comp_report.summary}"
                )
            else:
                lines_md = [
                    f"### Identified Compliance Findings ({comp_report.document_title} vs {comp_report.standard_name})",
                    comp_report.summary,
                ]
                for it in issue_items:
                    cite = f"[Page {it.page_number}]" if it.page_number else "[No passage cited]"
                    lines_md.append(
                        f"**{it.id} — {it.status}** {cite} *(Confidence: {it.confidence})*\n"
                        f"- **Requirement:** {it.requirement_description}\n"
                        f"- **Explanation:** {it.explanation}\n"
                        f"- **Corrective Action:** {it.recommendation}"
                    )
                    if it.evidence_text and it.page_number:
                        filtered_evidence.append(RetrievedEvidence(
                            document_id=comp_report.document_id,
                            document_title=comp_report.document_title,
                            page_number=it.page_number,
                            section_heading=f"Compliance {it.id}",
                            section_type="compliance_evidence",
                            chunk_id=f"{comp_report.document_id}_p{it.page_number}_{it.id}",
                            text_snippet=it.evidence_text,
                            score=0.70 if it.status == "NON-COMPLIANT" else 0.55,
                        ))
                assistant_content = "\n\n".join(lines_md)

    elif intent == "analysis_issues_query":
        if not active_doc_id:
            assistant_content = (
                "Select a specific document from the document selector to inspect its detected technical gaps, "
                "missing information areas, and evidence-linked recommendations."
            )
        else:
            report = analyze_technical_document(active_doc_id)
            gaps = [m for m in report.missing_info_items if m.status in ("POTENTIALLY MISSING", "INCONCLUSIVE")]
            recs = report.recommendation_items
            if not gaps and not recs:
                assistant_content = (
                    f"### Technical Analysis Summary — {report.document_title} ({report.inferred_document_category})\n\n"
                    f"No missing-information gaps or evidence-based recommendations were flagged in the current analysis.\n\n"
                    f"{report.executive_summary}"
                )
            else:
                lines_md = [
                    f"### Detected Technical Gaps & Recommendations — {report.document_title} ({report.inferred_document_category})",
                    report.executive_summary,
                ]
                for g in gaps:
                    cite = f"Page {g.page_number}" if g.page_number else "Full Document Checked"
                    lines_md.append(
                        f"**Missing Info: {g.area} — {g.status}** ({cite}, Confidence: {g.confidence})\n"
                        f"- **Explanation:** {g.explanation}\n"
                        f"- **Why It Matters:** {g.why_it_matters}\n"
                        f"- **Suggested Action:** {g.suggested_action}"
                    )
                for r in recs[:6]:
                    pcite = f"Page {r.page_number}" if r.page_number else "Document-level"
                    lines_md.append(
                        f"**Recommendation [{r.priority} • {r.category}]: {r.title}** ({pcite})\n"
                        f"- **Source:** {r.source_reference}\n"
                        f"- **Corrective Action:** {r.corrective_action}"
                    )
                assistant_content = "\n\n".join(lines_md)

    elif intent == "compliance_check":
        all_docs = load_all_documents()
        inline_checklist = _extract_inline_checklist_from_query(user_query)
        matched_std_doc = _match_uploaded_doc_in_query(user_query, exclude_id=active_doc_id)

        # Clarify target document if ambiguous
        target_id = active_doc_id
        if not target_id:
            if len(all_docs) == 1 and not matched_std_doc:
                target_id = all_docs[0].id
                doc_title = all_docs[0].original_filename
            else:
                doc_names = ", ".join(f"`{d.original_filename}`" for d in all_docs[:6]) or "none uploaded"
                assistant_content = (
                    "### Compliance Check Clarification Needed\n\n"
                    "Please identify both the **target document** to inspect and the **compliance standard or checklist**.\n\n"
                    f"- **Select a Target Document** from the document filter dropdown above (available: {doc_names}).\n"
                    "- **Provide the Standard / Checklist**: upload the standard/policy file or paste the numbered requirements checklist here, or use the **Compliance Checker** tab on the left."
                )

        if not assistant_content:
            if not matched_std_doc and not inline_checklist:
                named_std_m = re.search(
                    r"(?:comply\s+with|compliant\s+(?:with|against|to)|against)\s+(?:the\s+)?([A-Za-z0-9\-\.\s]{2,50}?)(?:\?|$|\.|,)",
                    user_query,
                    re.IGNORECASE,
                )
                named_std = named_std_m.group(1).strip() if named_std_m else "the applicable standard"
                assistant_content = (
                    "### Compliance Standard or Checklist Required\n\n"
                    f"To assess whether **`{doc_title or 'the target document'}`** complies with **{named_std}**, "
                    "please provide the applicable requirements:\n\n"
                    "1. **Upload the standard, policy, or checklist document** using Upload Document (or in the **Compliance Checker** tab), OR\n"
                    "2. **Paste the numbered requirements / checklist** directly in your message.\n\n"
                    "I will not invent standards, clauses, or requirements when they have not been uploaded or provided."
                )
            else:
                report = evaluate_on_demand_compliance(
                    target_document_id=target_id,
                    standard_document_id=matched_std_doc.id if matched_std_doc else None,
                    checklist_text=inline_checklist,
                )
                if report.needs_standard_clarification:
                    assistant_content = f"### Compliance Assessment Clarification\n\n{report.clarification_message}"
                else:
                    lines_md = [
                        f"### On-Demand Compliance Assessment (Retrieval-Only — No LLM Connected)",
                        f"**Target Document:** *{report.document_title}* | **Standard / Checklist:** *{report.standard_name}*",
                        report.summary,
                    ]
                    for item in report.items:
                        cite = f"[Page {item.page_number} of {item.target_document_title or report.document_title}]" if item.page_number else "[No matching evidence found]"
                        ev_line = f'> "{item.evidence_text}"' if item.evidence_text else "> No qualifying supporting evidence found in the target document."
                        miss_str = f"\n- **Missing Information:** {'; '.join(item.missing_information)}" if item.missing_information else ""
                        lines_md.append(
                            f"**{item.id} — {item.status}** {cite}\n"
                            f"- **Requirement:** {item.requirement_description}\n"
                            f"{ev_line}\n"
                            f"- **Explanation:** {item.explanation}{miss_str}\n"
                            f"- **Recommended Action:** {item.recommendation}"
                        )
                        if item.evidence_text and item.page_number:
                            filtered_evidence.append(RetrievedEvidence(
                                document_id=report.document_id,
                                document_title=report.document_title,
                                page_number=item.page_number,
                                section_heading=f"Compliance Check {item.id}",
                                section_type="compliance_evidence",
                                chunk_id=f"{report.document_id}_p{item.page_number}_{item.id}",
                                text_snippet=item.evidence_text,
                                score=0.75 if item.status == "COMPLIANT" else 0.45,
                            ))
                    assistant_content = "\n\n".join(lines_md)

    elif intent == "standard_query":
        matched_std_doc = _match_uploaded_doc_in_query(user_query, exclude_id=None)
        named_std_m = re.search(
            r"(?:what\s+(?:does|do)\s+(?:the\s+)?|according\s+to\s+(?:the\s+)?|requirements\s+(?:of|in|under)\s+(?:the\s+)?)([A-Za-z0-9\-\.\s]{2,45}?)(?:\s+(?:say|state|require|specify|cover)\b|\?|$|,)",
            user_query,
            re.IGNORECASE,
        )
        named_std_phrase = named_std_m.group(1).strip() if named_std_m else ""

        # Check if user explicitly named an un-uploaded standard
        external_std_keywords = ("iso", "hipaa", "gdpr", "soc 2", "soc2", "pci", "owasp", "ieee", "nist", "standard", "policy", "checklist")
        asks_specific_named = bool(named_std_phrase) and any(k in named_std_phrase.lower() for k in external_std_keywords)

        search_doc_id = active_doc_id
        if not active_doc_id and matched_std_doc:
            search_doc_id = matched_std_doc.id
        elif asks_specific_named:
            # Verify whether the selected document actually matches the named standard
            if active_doc_id and doc_title:
                active_low = doc_title.lower()
                phrase_tokens = [t for t in re.split(r"[\s\-_]+", named_std_phrase.lower()) if len(t) >= 3 and t not in ("the", "standard", "policy", "checklist")]
                if not phrase_tokens or not any(t in active_low for t in phrase_tokens):
                    search_doc_id = None
                    assistant_content = (
                        f"No uploaded standard or policy document matching **'{named_std_phrase}'** was found. "
                        f"Please upload that document first so I can retrieve its exact clauses with page citations."
                    )
            else:
                assistant_content = (
                    f"No uploaded standard or policy document matching **'{named_std_phrase}'** was found. "
                    f"Please upload that document first so I can retrieve its exact clauses with page citations."
                )

        if not assistant_content:
            evidence = retrieve_evidence(user_query, document_id=search_doc_id, max_results=4)
            filtered_evidence = [
                e for e in evidence
                if e.score >= 0.22 and (not search_doc_id or e.document_id == search_doc_id)
            ]
            if not filtered_evidence:
                assistant_content = "Insufficient evidence in the uploaded documents."
            else:
                header = "### Retrieved Standard Clauses (Retrieval-Only — No LLM Connected)\n\n"
                passages_text = [
                    f"**Clause {i}** — *{ev.document_title}* [Page {ev.page_number}, Section: `{ev.section_heading}`] "
                    f"(Relevance Score: {ev.score:.3f}):\n"
                    f"> \"{ev.text_snippet}\""
                    for i, ev in enumerate(filtered_evidence, 1)
                ]
                assistant_content = header + "\n\n".join(passages_text)

    else:
        # Capability A: Ordinary Document Q&A via MiniLM + ChromaDB
        evidence = retrieve_evidence(user_query, document_id=active_doc_id, max_results=4)
        filtered_evidence = [
            e for e in evidence
            if e.score >= 0.22 and (not active_doc_id or e.document_id == active_doc_id)
        ]

        if not filtered_evidence:
            assistant_content = "Insufficient evidence in the uploaded documents."
        else:
            header = "### Retrieved Document Evidence (Retrieval-Only — No LLM Connected)\n\n"
            passages_text = [
                f"**Passage {i}** — *{ev.document_title}* [Page {ev.page_number}, Section: `{ev.section_heading}`] "
                f"(Relevance Score: {ev.score:.3f}):\n"
                f"> \"{ev.text_snippet}\""
                for i, ev in enumerate(filtered_evidence, 1)
            ]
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
