"""
=============================================================
  CHROMADB SERVICE  —  backend/services/chroma_service.py
=============================================================
Provides:
  - Persistent ChromaDB vector storage in chroma_db/
  - Two strict separate collections:
      1. 'uploaded_documents' (user-uploaded research papers & technical documents)
      2. 'trusted_reference_materials' (guide-approved reference specs & standards)
  - True 384-dimensional dense semantic sentence embeddings using
    Chroma's native ONNXMiniLM_L6_V2 model (all-MiniLM-L6-v2)
  - Semantic section-aware chunking preserving section boundaries,
    headings, and tagging bibliography/references to prevent retrieval bugs.
  - Hybrid semantic + metadata-filtered passage retrieval.
=============================================================
"""

import concurrent.futures
import logging
import os
import re
from pathlib import Path
from typing import Any

import chromadb
from chromadb.config import Settings
from chromadb.utils import embedding_functions

from backend.config import CHROMA_DB_DIR
from backend.models.schemas import PageContent, RetrievedEvidence

logger = logging.getLogger(__name__)

# Collection Names
UPLOADED_DOCS_COLLECTION = "uploaded_documents"
REFERENCE_MATERIALS_COLLECTION = "trusted_reference_materials"

# Model Details
EMBEDDING_MODEL_NAME = "all-MiniLM-L6-v2"
EMBEDDING_DIM = 384

# Global singletons
_chroma_client: chromadb.PersistentClient | None = None
_embedding_fn: Any = None
_uploaded_collection = None
_reference_collection = None
_indexing_progress: dict[str, dict[str, Any]] = {}


def get_indexing_progress(doc_id: str) -> dict[str, Any] | None:
    """Return live or most recent indexing progress snapshot for a document."""
    snap = _indexing_progress.get(doc_id)
    return dict(snap) if snap else None


def get_embedding_function():
    """
    Load the consistent ONNXMiniLM_L6_V2 embedding function (384-dim).
    Reuses the local cache at ~/.cache/chroma/onnx_models/all-MiniLM-L6-v2
    without silently substituting models, and enforces a startup timeout
    so blocked cache/network access fails fast with a clear error.
    """
    global _embedding_fn
    if _embedding_fn is None:
        cache_dir = Path(
            getattr(
                embedding_functions.ONNXMiniLM_L6_V2,
                "DOWNLOAD_PATH",
                Path.home() / ".cache" / "chroma" / "onnx_models" / EMBEDDING_MODEL_NAME,
            )
        )
        onnx_file = cache_dir / "onnx" / "model.onnx"
        cache_ready = onnx_file.is_file()
        if cache_ready:
            logger.info(f"Reusing local ONNX MiniLM cache at {cache_dir}")
        else:
            logger.warning(
                f"Local ONNX MiniLM cache not found at {onnx_file}; initialization may require cache/network access."
            )

        timeout_sec = float(os.getenv("DOCUMIND_EMBED_INIT_TIMEOUT", "30"))

        def _init_onnx():
            return embedding_functions.ONNXMiniLM_L6_V2()

        executor = concurrent.futures.ThreadPoolExecutor(max_workers=1)
        future = executor.submit(_init_onnx)
        try:
            _embedding_fn = future.result(timeout=timeout_sec)
            logger.info(f"Loaded embedding function '{EMBEDDING_MODEL_NAME}' ({EMBEDDING_DIM} dims).")
        except concurrent.futures.TimeoutError as exc:
            future.cancel()
            raise RuntimeError(
                f"Timed out after {timeout_sec:.0f}s initializing {EMBEDDING_MODEL_NAME} "
                f"(expected cache: {onnx_file}). Verify file permissions on {cache_dir} "
                f"or network access for first-time download."
            ) from exc
        except Exception as exc:
            logger.error(f"Failed to load ONNXMiniLM_L6_V2 (cache={cache_dir}): {exc}")
            raise RuntimeError(
                f"Unable to initialize {EMBEDDING_MODEL_NAME} from {cache_dir}: {exc}. "
                f"Check local model cache permissions or restore {onnx_file}."
            ) from exc
        finally:
            executor.shutdown(wait=False)
    return _embedding_fn


def get_chroma_client() -> chromadb.PersistentClient:
    """Return persistent ChromaDB client."""
    global _chroma_client
    if _chroma_client is None:
        CHROMA_DB_DIR.mkdir(parents=True, exist_ok=True)
        _chroma_client = chromadb.PersistentClient(path=str(CHROMA_DB_DIR))
        logger.info(f"Initialized PersistentClient at {CHROMA_DB_DIR}")
    return _chroma_client


def get_uploaded_collection():
    """Collection A: Uploaded Documents only."""
    global _uploaded_collection
    if _uploaded_collection is None:
        client = get_chroma_client()
        fn = get_embedding_function()
        _uploaded_collection = client.get_or_create_collection(
            name=UPLOADED_DOCS_COLLECTION,
            embedding_function=fn,
            metadata={"hnsw:space": "cosine", "description": "User uploaded multi-format technical documents"}
        )
    return _uploaded_collection


def get_reference_collection():
    """Collection B: Guide-Approved Reference Materials & Standards only."""
    global _reference_collection
    if _reference_collection is None:
        client = get_chroma_client()
        fn = get_embedding_function()
        _reference_collection = client.get_or_create_collection(
            name=REFERENCE_MATERIALS_COLLECTION,
            embedding_function=fn,
            metadata={"hnsw:space": "cosine", "description": "Trusted standards, datasheets, and specifications"}
        )
    return _reference_collection


# ─────────────────────────────────────────────────────────────
# SECTION-AWARE SEMANTIC CHUNKING
# ─────────────────────────────────────────────────────────────

# Known section patterns in technical documents & research papers
HEADING_PATTERNS = [
    (r"^(?:abstract)\b", "Abstract", "abstract"),
    (r"^(?:1\.?|i\.?)\s*(?:introduction)\b", "1 Introduction", "introduction"),
    (r"^introduction\b", "1 Introduction", "introduction"),
    (r"^(?:2\.?|ii\.?)\s*(?:background|related work)\b", "2 Background & Related Work", "related_work"),
    (r"^(?:background|related work)\b", "2 Background & Related Work", "related_work"),
    (r"^(?:3\.?|iii\.?)\s*(?:model architecture|architecture)\b", "3 Model Architecture", "architecture"),
    (r"^(?:model architecture|architecture|system design)\b", "3 Model Architecture", "architecture"),
    (r"^(?:\d+(?:\.\d+)*\.?\s*)?(?:methodology|proposed approach|proposed method|proposed system|implementation)\b", "Methodology & Proposed Approach", "methodology"),
    (r"^(?:3\.1)\s*(?:encoder and decoder|encoder stack)\b", "3.1 Encoder and Decoder Stacks", "architecture"),
    (r"^(?:3\.2)\s*(?:attention)\b", "3.2 Attention", "architecture"),
    (r"^(?:3\.2\.1)\s*(?:scaled dot-product)\b", "3.2.1 Scaled Dot-Product Attention", "architecture"),
    (r"^scaled dot-product attention\b", "3.2.1 Scaled Dot-Product Attention", "architecture"),
    (r"^(?:3\.2\.2)\s*(?:multi-head attention)\b", "3.2.2 Multi-Head Attention", "architecture"),
    (r"^multi-head attention\b", "3.2.2 Multi-Head Attention", "architecture"),
    (r"^(?:3\.2\.3)\s*(?:applications of attention)\b", "3.2.3 Applications of Attention in our Model", "architecture"),
    (r"^(?:3\.3)\s*(?:position-wise feed-forward)\b", "3.3 Position-wise Feed-Forward Networks", "architecture"),
    (r"^(?:3\.4)\s*(?:embeddings and softmax)\b", "3.4 Embeddings and Softmax", "architecture"),
    (r"^(?:3\.5)\s*(?:positional encoding)\b", "3.5 Positional Encoding", "architecture"),
    (r"^positional encoding\b", "3.5 Positional Encoding", "architecture"),
    (r"^(?:4\.?|iv\.?)\s*(?:why self-attention)\b", "4 Why Self-Attention", "discussion"),
    (r"^why self-attention\b", "4 Why Self-Attention", "discussion"),
    (r"^(?:\d+(?:\.\d+)*\.?\s*)?(?:experiments|experimental setup|evaluation)\b", "Experiments & Evaluation", "experiments"),
    (r"^(?:5\.?|v\.?)\s*(?:training)\b", "5 Training (Methodology)", "methodology"),
    (r"^(?:5\.1)\s*(?:training data)\b", "5.1 Training Data and Batching", "methodology"),
    (r"^(?:5\.2)\s*(?:hardware and schedule)\b", "5.2 Hardware and Schedule", "methodology"),
    (r"^(?:5\.3)\s*(?:optimizer)\b", "5.3 Optimizer", "methodology"),
    (r"^(?:5\.4)\s*(?:regularization)\b", "5.4 Regularization", "methodology"),
    (r"^(?:6\.?|vi\.?)\s*(?:results)\b", "6 Results", "results"),
    (r"^(?:6\.1)\s*(?:machine translation)\b", "6.1 Machine Translation Results", "results"),
    (r"^(?:6\.2)\s*(?:model variations)\b", "6.2 Model Variations Results", "results"),
    (r"^(?:6\.3)\s*(?:english constituency parsing)\b", "6.3 English Constituency Parsing Results", "results"),
    (r"^(?:results|findings|observations)\b", "Results & Findings", "results"),
    (r"^(?:7\.?|vii\.?)\s*(?:conclusion)\b", "7 Conclusion", "conclusion"),
    (r"^conclusion\b", "7 Conclusion", "conclusion"),
    (r"^(?:\d+(?:\.\d+)*\.?\s*)?discussion\s*$", "Discussion", "discussion"),
    (r"^(?:acknowledgements|acknowledgments)\s*$", "Acknowledgements", "acknowledgements"),
    (r"^(?:\d+(?:\.\d+)*\.?\s*)?(?:references|bibliography|works cited)\s*$", "References", "references"),
    (r"^attention visualizations\s*$", "Appendix: Attention Visualizations", "appendix"),
]


_CONTROL_ID_ONLY_RE = re.compile(r"^([A-Z]{2,4}-\d+(?:\(\d+\))?)$")
_CONTROL_ID_WITH_TITLE_RE = re.compile(r"^([A-Z]{2,4}-\d+(?:\(\d+\))?)\s+([A-Z][A-Za-z0-9\s,&/\-\(\):]{2,80})$")
_RUNNING_ARTIFACT_RE = re.compile(
    r"^(?:page\s*\d+|pg\.?\s*\d+|p\.?\s*\d+|chapter\s+(?:one|two|three|four|five|six|seven|eight|nine|ten|\d+)|"
    r"nist\s+sp\s+800[\-\d]+.*|security\s+and\s+privacy\s+controls.*|control\s+number|control\s+name|"
    r"control\s+enhancement\s+name|implemented\s+by(?:\s+assurance)?|assurance|w:\s*(?:moved|incorporated).*)$",
    re.IGNORECASE,
)


def detect_heading(line: str) -> tuple[str, str] | None:
    """
    Detect genuine structural headings, subsections, and security control identifiers
    (e.g. 'AC-2: Account Management', 'AC-21: ...') while filtering out running page labels
    ('PAGE 55'), repeating headers ('CHAPTER THREE'), and inline field prefixes ('Discussion: ...').
    """
    stripped = line.strip()
    clean = stripped.lower()
    if not clean or len(clean) > 95:
        return None

    # Ignore running headers, footers, page labels, and table column headers
    if _RUNNING_ARTIFACT_RE.match(stripped) or stripped.startswith("_") or "this publication is available free of charge" in clean:
        return None
    if re.match(r"^(?:control|discussion|related controls|references|control enhancements)\s*:", clean):
        return None

    # Avoid matching mid-sentence prose mentions ending with period
    if stripped.endswith(".") and len(stripped.split()) > 5:
        return None

    # Detect security/compliance control identifiers with titles (e.g., "AC-21 USER-BASED COLLABORATION")
    m_ctrl = _CONTROL_ID_WITH_TITLE_RE.match(stripped)
    if m_ctrl:
        ctrl_id = m_ctrl.group(1).upper()
        ctrl_title = re.sub(r"\s+", " ", m_ctrl.group(2)).strip()
        if not _RUNNING_ARTIFACT_RE.match(ctrl_title) and not ctrl_title.startswith("W:"):
            formatted_title = ctrl_title.title() if ctrl_title.isupper() else ctrl_title
            return f"{ctrl_id}: {formatted_title}"[:75], "body"

    # Check known section patterns
    for pattern, heading_name, section_type in HEADING_PATTERNS:
        if re.search(pattern, clean):
            return heading_name, section_type

    # Check generic numbered heading (e.g. "3.2 Attention Mechanism", "2.1 Security & Privacy")
    m = re.match(r"^(\d+(?:\.\d+)*\.?)\s+([A-Z][a-zA-Z0-9\s&/,\-:]{2,65})$", stripped)
    if m:
        title_low = m.group(2).lower()
        sec_type = "body"
        if any(k in title_low for k in ["method", "approach", "training", "optimizer", "setup", "implementation"]):
            sec_type = "methodology"
        elif any(k in title_low for k in ["architecture", "design", "model", "encoder", "decoder", "attention"]):
            sec_type = "architecture"
        elif any(k in title_low for k in ["result", "finding", "benchmark", "performance", "translation", "parsing"]):
            sec_type = "results"
        elif any(k in title_low for k in ["experiment", "evaluation"]):
            sec_type = "experiments"
        elif any(k in title_low for k in ["discussion", "limitation"]):
            sec_type = "discussion"
        elif any(k in title_low for k in ["conclusion", "summary"]):
            sec_type = "conclusion"
        elif any(k in title_low for k in ["related work", "background", "literature"]):
            sec_type = "related_work"
        return stripped[:65], sec_type

    # Check short ALL-CAPS headings (excluding running page labels, chapter banners, table headers, and withdrawn stubs)
    if stripped.isupper() and 2 <= len(stripped.split()) <= 8 and any(c.isalpha() for c in stripped):
        if any(r in clean for r in ["reference", "bibliography", "works cited"]):
            return "References", "references"
        if "acknowledg" in clean:
            return "Acknowledgements", "acknowledgements"
        if re.match(r"^(?:page|chapter|section|table|figure|appendix)\s+\d+$", clean):
            return None
        return stripped.title()[:65], "body"

    return None


def _is_front_matter_metadata_line(line_str: str) -> bool:
    """Detect copyright, attribution, email addresses, affiliations, and arXiv/conference metadata."""
    low = line_str.strip().lower()
    if re.search(r"[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+", line_str):
        return True
    if any(cue in low for cue in [
        "proper attribution",
        "grants permission to reproduce",
        "journalistic or scholarly works",
        "equal contribution",
        "author contributions:",
        "work performed while",
        "conference on neural information processing",
        "arxiv:",
        "all rights reserved",
        "google brain",
        "google research",
        "university of toronto",
    ]):
        return True
    if re.match(r"^[∗\*†‡]+\s*(?:work performed|equal contribution)", low):
        return True
    return False


def _merge_split_numbered_headings(lines: list[str]) -> list[str]:
    """
    Merge split headings separated onto adjacent lines by PyMuPDF:
      - Numbered headings: '3.1' + 'Encoder and Decoder Stacks' -> '3.1 Encoder and Decoder Stacks'
      - Control ID headings: 'AC-21' + 'COLLABORATION AND INFORMATION SHARING' -> 'AC-21 COLLABORATION AND INFORMATION SHARING'
    """
    merged: list[str] = []
    idx = 0
    while idx < len(lines):
        cur = lines[idx]
        if idx + 1 < len(lines):
            nxt = lines[idx + 1]
            # Split control identifier + control title (NIST SP 800-53 layout)
            if _CONTROL_ID_ONLY_RE.match(cur):
                if (
                    3 <= len(nxt) <= 80
                    and not nxt.endswith(".")
                    and not _RUNNING_ARTIFACT_RE.match(nxt)
                    and not nxt.lower().startswith(("w:", "control:", "discussion:", "related controls:"))
                    and re.match(r"^[A-Z][A-Za-z0-9\s,&/\-\(\):]{2,}$", nxt)
                ):
                    merged.append(f"{cur} {nxt}")
                    idx += 2
                    continue
            # Split numbered section + title
            if re.match(r"^\d+(?:\.\d+)*\.?$", cur):
                if (
                    3 <= len(nxt) <= 75
                    and not nxt.endswith(".")
                    and re.match(r"^[A-Z][a-zA-Z0-9\s&/,\-:]{2,}$", nxt)
                    and not any(bad in nxt.lower() for bad in ["table ", "figure ", "model", "bleu"])
                ):
                    merged.append(f"{cur} {nxt}")
                    idx += 2
                    continue
        merged.append(cur)
        idx += 1
    return merged


def chunk_document_pages(
    pages: list[PageContent],
    doc_id: str,
    doc_title: str,
    target_chunk_words: int = 140,
    overlap_words: int = 20,
) -> list[dict]:
    """
    Split extracted pages into semantically cohesive chunks.
    Preserves:
      - Section headings & section types
      - Page boundaries and page numbers
      - Bibliography classification (prevents retrieval pollution)
      - Configurable chunk size (~140 words / ~600 chars) with ~20-word overlap
    """
    chunks = []
    chunk_counter = 0

    current_heading = "Document Content"
    current_section_type = "body"

    def _flush_block(lines_buf: list[str], p_num: int, heading: str, sec_type: str):
        nonlocal chunk_counter
        if not lines_buf:
            return
        block_text = " ".join(lines_buf)
        words = block_text.split()
        if not words:
            return
        pad_tokens = sum(1 for w in words if w in ("<EOS>", "<pad>"))
        eff_sec_type = "appendix" if (len(words) > 10 and pad_tokens / len(words) > 0.15) else sec_type
        start = 0
        while start < len(words):
            end = min(start + target_chunk_words, len(words))
            sub_words = words[start:end]
            chunk_counter += 1
            chunks.append({
                "chunk_id": f"{doc_id}_p{p_num}_c{chunk_counter}",
                "doc_id": doc_id,
                "doc_title": doc_title,
                "page_number": p_num,
                "section_heading": heading,
                "section_type": eff_sec_type,
                "text": " ".join(sub_words),
                "word_count": len(sub_words),
            })
            if end >= len(words):
                break
            start += max(1, target_chunk_words - overlap_words)

    for page in pages:
        p_num = page.page_number
        raw_text = page.text.strip()
        if not raw_text or not page.has_text:
            continue

        raw_lines = [line.strip() for line in raw_text.split("\n") if line.strip()]
        lines = _merge_split_numbered_headings(raw_lines)

        dotted_toc_lines = sum(1 for line in lines if re.search(r"\.{4,}\s*(?:[ivxlcdm]+|\d+)\s*$", line.lower()))
        has_toc_header = any(
            re.match(r"^(?:table of contents|contents)\s*$", ln.lower())
            for ln in lines[:4]
        )
        is_toc_page = dotted_toc_lines >= 4 or (has_toc_header and dotted_toc_lines >= 2)

        # Isolate Page 1 front-matter (attribution/copyright/author/email header) cleanly as 'metadata'
        if p_num == 1 and current_section_type == "body":
            if any(_is_front_matter_metadata_line(ln) for ln in lines[:35]):
                current_heading = "Title, Authors & Attribution"
                current_section_type = "metadata"

        # Detect genuine bibliography pages (>= 3 formatted '[N] Author...' entries or top 'References' header)
        bracket_citations_count = sum(1 for line in lines if re.match(r"^\[\d+\]\s+[A-Z]", line))
        has_ref_heading_at_top = any(
            re.match(r"^(?:references|bibliography|works cited)\s*:?\s*$", ln.lower())
            for ln in lines[:5]
        )
        is_references_page = bracket_citations_count >= 3 or has_ref_heading_at_top

        has_appendix_table_header = (
            any(re.match(r"^appendix\s+[a-z]\b", ln.lower()) for ln in lines[:8])
            and ("CONTROL" in lines and "IMPLEMENTED" in lines)
        )
        if is_toc_page:
            current_heading = "Table of Contents"
            current_section_type = "toc"
        elif is_references_page:
            current_heading = "References"
            current_section_type = "references"
        elif has_appendix_table_header:
            current_heading = "Appendix Reference Tables"
            current_section_type = "appendix"
        elif p_num > 1 and current_section_type in ("metadata", "toc", "appendix"):
            current_heading = "Document Content"
            current_section_type = "body"
        elif p_num > 1 and current_section_type in ("references", "acknowledgements") and bracket_citations_count < 2:
            # Do not let a mid-document references/acknowledgements page contaminate subsequent body pages
            current_heading = "Document Content"
            current_section_type = "body"

        # Build sections by scanning lines for detected headings
        current_block_lines: list[str] = []
        for line_str in lines:
            # Detect footnotes / author contribution blocks
            if re.match(r"^[∗\*\s]*equal contribution", line_str.lower()) or "author contributions:" in line_str.lower():
                _flush_block(current_block_lines, p_num, current_heading, current_section_type)
                current_block_lines = []
                current_heading = "Author Contributions & Metadata"
                current_section_type = "metadata"
                current_block_lines.append(line_str)
                continue

            if current_section_type == "appendix":
                current_block_lines.append(line_str)
                continue

            heading_info = detect_heading(line_str)
            if heading_info:
                _flush_block(current_block_lines, p_num, current_heading, current_section_type)
                current_block_lines = []
                current_heading, current_section_type = heading_info
                continue

            if re.match(r"^\[\d+\]\s+[A-Z][a-zA-Z\-]+", line_str) and not line_str.startswith("[16],"):
                if current_section_type != "references":
                    _flush_block(current_block_lines, p_num, current_heading, current_section_type)
                    current_block_lines = []
                current_heading = "References"
                current_section_type = "references"

            current_block_lines.append(line_str)

        # Flush remaining block lines for the page
        _flush_block(current_block_lines, p_num, current_heading, current_section_type)

    return chunks


# ─────────────────────────────────────────────────────────────
# INDEXING, STATUS & DELETION IN CHROMADB
# ─────────────────────────────────────────────────────────────

def get_document_chunk_count(doc_id: str, collection_name: str = UPLOADED_DOCS_COLLECTION) -> int:
    """Return the exact number of indexed chunks stored in ChromaDB for a given doc_id."""
    if not doc_id:
        return 0
    try:
        coll = get_uploaded_collection() if collection_name == UPLOADED_DOCS_COLLECTION else get_reference_collection()
        res = coll.get(where={"doc_id": doc_id}, include=[])
        return len(res.get("ids", [])) if res else 0
    except Exception as exc:
        logger.warning(f"Could not count chunks for doc_id={doc_id}: {exc}")
        return 0


def index_document_with_metrics(
    doc_id: str,
    title: str,
    pages: list[PageContent],
    collection_name: str = UPLOADED_DOCS_COLLECTION,
    file_type: str | None = None,
    document_type: str = "research_paper",
) -> dict[str, Any]:
    """
    Chunk extracted pages, explicitly compute and verify 384-dim semantic embeddings,
    persist into ChromaDB without duplicates, track live progress, and return full metrics.
    """
    total_pages = len(pages)
    extracted_pages = sum(1 for p in pages if p.has_text)
    failed_pages = total_pages - extracted_pages

    _indexing_progress[doc_id] = {
        "doc_id": doc_id,
        "stage": "chunking",
        "percent": 10,
        "total_pages": total_pages,
        "extracted_pages": extracted_pages,
        "failed_pages": failed_pages,
        "chunks_created": 0,
        "embeddings_generated": 0,
        "vectors_stored": 0,
    }

    coll = get_uploaded_collection() if collection_name == UPLOADED_DOCS_COLLECTION else get_reference_collection()
    emb_fn = get_embedding_function()

    resolved_file_type = (
        file_type.lower().lstrip(".")
        if file_type
        else (Path(title).suffix.lower().lstrip(".") or "pdf")
    )

    chunks = chunk_document_pages(pages, doc_id=doc_id, doc_title=title)
    chunks_created = len(chunks)
    if not chunks:
        logger.warning(f"No text chunks found for '{title}' (doc_id={doc_id})")
        _indexing_progress[doc_id].update({
            "stage": "failed",
            "percent": 100,
            "chunks_created": 0,
            "embeddings_generated": 0,
            "vectors_stored": 0,
        })
        return dict(_indexing_progress[doc_id])

    _indexing_progress[doc_id].update({
        "stage": "cleaning_previous",
        "percent": 15,
        "chunks_created": chunks_created,
    })

    # Clean existing chunks for this doc_id to guarantee zero duplicates on re-index
    for filter_key in ("doc_id", "document_id"):
        try:
            coll.delete(where={filter_key: doc_id})
        except Exception:
            pass

    ids: list[str] = []
    documents: list[str] = []
    metadatas: list[dict[str, Any]] = []

    for idx, c in enumerate(chunks, 1):
        ids.append(c["chunk_id"])
        documents.append(c["text"])
        metadatas.append({
            "doc_id": c["doc_id"],
            "doc_title": c["doc_title"],
            "page_number": int(c["page_number"]),
            "section_heading": c["section_heading"],
            "section_type": c["section_type"],
            "file_type": resolved_file_type,
            "document_type": document_type,
            "chunk_index": idx,
            "word_count": int(c["word_count"]),
            "chunk_id": c["chunk_id"],
        })

    # Generate verified 384-dim embeddings and insert in batches
    batch_size = 64
    embeddings_generated = 0
    total_count = len(ids)

    for i in range(0, total_count, batch_size):
        b_ids = ids[i : i + batch_size]
        b_docs = documents[i : i + batch_size]
        b_meta = metadatas[i : i + batch_size]

        raw_embs = emb_fn(b_docs)
        b_embs = [list(map(float, emb)) for emb in raw_embs]
        if len(b_embs) != len(b_docs):
            raise RuntimeError(
                f"Embedding count mismatch for '{title}': expected {len(b_docs)}, got {len(b_embs)}"
            )
        if any(len(emb) != EMBEDDING_DIM for emb in b_embs):
            raise RuntimeError(f"Embedding dimension mismatch: expected {EMBEDDING_DIM}")

        embeddings_generated += len(b_embs)
        coll.add(ids=b_ids, embeddings=b_embs, documents=b_docs, metadatas=b_meta)

        done_count = min(i + batch_size, total_count)
        pct = 15 + int(80 * (done_count / total_count))
        _indexing_progress[doc_id].update({
            "stage": f"embedding_and_storing ({done_count}/{total_count})",
            "percent": pct,
            "embeddings_generated": embeddings_generated,
            "vectors_stored": done_count,
        })

    # Re-verify actual stored vector count directly from ChromaDB
    vectors_stored = get_document_chunk_count(doc_id, collection_name=collection_name)
    _indexing_progress[doc_id].update({
        "stage": "completed" if vectors_stored == chunks_created else "incomplete",
        "percent": 100,
        "chunks_created": chunks_created,
        "embeddings_generated": embeddings_generated,
        "vectors_stored": vectors_stored,
    })

    logger.info(
        f"Indexed '{title}' (doc_id={doc_id}, file_type={resolved_file_type}): "
        f"pages={extracted_pages}/{total_pages}, chunks={chunks_created}, "
        f"embeddings={embeddings_generated}, vectors_stored={vectors_stored} in '{collection_name}'"
    )
    return dict(_indexing_progress[doc_id])


def index_document_in_chroma(
    doc_id: str,
    title: str,
    pages: list[PageContent],
    collection_name: str = UPLOADED_DOCS_COLLECTION,
    file_type: str | None = None,
    document_type: str = "research_paper",
) -> int:
    """
    Chunk extracted pages, generate true 384-dim semantic embeddings,
    and persist into specified ChromaDB collection without duplicates.
    """
    metrics = index_document_with_metrics(
        doc_id=doc_id,
        title=title,
        pages=pages,
        collection_name=collection_name,
        file_type=file_type,
        document_type=document_type,
    )
    return int(metrics.get("vectors_stored", 0))


def delete_from_chroma(doc_id: str):
    """
    Purge all vector records for a specific document from ChromaDB collections.
    Does NOT affect other documents or trusted reference materials.
    """
    try:
        coll = get_uploaded_collection()
        coll.delete(where={"doc_id": doc_id})
        logger.info(f"Purged doc_id={doc_id} from {UPLOADED_DOCS_COLLECTION}")
    except Exception as exc:
        logger.warning(f"Could not purge {doc_id} from {UPLOADED_DOCS_COLLECTION}: {exc}")


# ─────────────────────────────────────────────────────────────
# SIMILARITY SEARCH WITH BIBLIOGRAPHY FILTERING
# ─────────────────────────────────────────────────────────────

_QUERY_STOPWORDS = {
    "what", "which", "where", "when", "why", "how", "who", "does", "did", "are",
    "is", "was", "were", "the", "and", "for", "with", "from", "that", "this",
    "these", "those", "into", "about", "paper", "document", "mentioned", "explain",
    "describe", "tell", "give", "between", "over", "main", "key",
}


def query_chroma(
    query: str,
    doc_id: str | None = None,
    top_k: int = 4,
    collection_name: str = UPLOADED_DOCS_COLLECTION,
    allow_references: bool = False,
) -> list[dict]:
    """
    Perform question-aware hybrid semantic + metadata-filtered similarity search against ChromaDB.
      - Excludes 'references', 'metadata', 'acknowledgements', and noisy 'appendix' grids
        for ordinary technical queries unless the query explicitly asks about them.
      - Transforms ChromaDB cosine distance into cosine similarity: sim = max(0.0, min(1.0, 1.0 - dist)).
      - Prioritizes methodology/architecture, findings/results/conclusion, or discussion sections
        according to query intent, validating actual passage content and ensuring diversity
        when multiple intents (e.g., "methodology and findings") appear in one question.
    """
    coll = get_uploaded_collection() if collection_name == UPLOADED_DOCS_COLLECTION else get_reference_collection()
    count = coll.count()
    if count == 0:
        return []

    q_lower = query.lower()
    query_terms = [w for w in re.findall(r"\b[a-z0-9\-]{3,}\b", q_lower) if w not in _QUERY_STOPWORDS]

    is_asking_references = any(k in q_lower for k in ["reference", "bibliography", "cite", "who wrote", "paper cited"])
    is_asking_metadata = any(k in q_lower for k in [
        "author", "email", "mail", "affiliation", "institution",
        "copyright", "attribution", "permission", "acknowledg", "contact",
    ])
    is_asking_appendix = any(k in q_lower for k in ["visualization", "attention head", "appendix"])
    is_asking_toc = any(k in q_lower for k in ["table of contents", "contents page"])

    excluded_types: list[str] = []
    if not allow_references and not is_asking_references:
        excluded_types.append("references")
    if not is_asking_metadata:
        excluded_types.extend(["metadata", "acknowledgements"])
    if not is_asking_appendix:
        excluded_types.append("appendix")
    if not is_asking_toc:
        excluded_types.append("toc")

    if doc_id:
        if excluded_types:
            where_filter = {
                "$and": [
                    {"doc_id": doc_id},
                    {"section_type": {"$nin": excluded_types}},
                ]
            }
        else:
            where_filter = {"doc_id": doc_id}
    else:
        where_filter = {"section_type": {"$nin": excluded_types}} if excluded_types else None

    # Query intents
    wants_methodology = any(k in q_lower for k in [
        "methodology", "method", "approach", "technique", "training", "optimizer",
        "implementation", "setup", "proposed", "how does", "how was",
    ])
    wants_findings = any(k in q_lower for k in [
        "finding", "findings", "result", "results", "outcome", "evaluation",
        "performance", "bleu", "achieve", "achieved", "conclusion", "observations",
    ])
    wants_architecture = any(k in q_lower for k in [
        "architecture", "design", "component", "encoder", "decoder", "stack", "structure", "transformer",
    ])
    wants_limitations = any(k in q_lower for k in [
        "limitation", "limitations", "drawback", "weakness", "future work", "restricted", "complexity",
    ])
    wants_objective = any(k in q_lower for k in [
        "objective", "goal", "purpose", "why introduce", "main contribution", "overview", "summarize",
    ])

    candidate_k = min(max(top_k * 10, 40), count)
    try:
        res = coll.query(
            query_texts=[query],
            n_results=candidate_k,
            where=where_filter,
            include=["documents", "metadatas", "distances"],
        )
    except Exception as exc:
        logger.warning(f"ChromaDB query with filter failed, retrying with doc_id filter only: {exc}")
        try:
            res = coll.query(
                query_texts=[query],
                n_results=candidate_k,
                where={"doc_id": doc_id} if doc_id else None,
                include=["documents", "metadatas", "distances"],
            )
        except Exception as err:
            logger.error(f"ChromaDB query failed completely: {err}")
            return []

    def _score_candidate(doc_txt: str, meta_dict: dict, dist_val: float) -> dict | None:
        if doc_id and meta_dict.get("doc_id") != doc_id:
            return None

        sec_type = meta_dict.get("section_type", "body")
        if sec_type in excluded_types:
            return None

        heading_lower = meta_dict.get("section_heading", "").lower()
        doc_lower = doc_txt.lower()

        # Filter TOC dotted lines if not explicitly requested
        if not is_asking_toc and len(re.findall(r"\.{4,}\s*(?:[ivxlcdm]+|\d+)", doc_lower)) >= 1:
            return None

        # Filter copyright/email/disclaimer boilerplate out unless metadata explicitly requested
        if not is_asking_metadata and (
            "proper attribution is provided" in doc_lower
            or "grants permission to reproduce" in doc_lower
            or "not intended to imply recommendation or endorsement" in doc_lower
            or len(re.findall(r"[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.", doc_txt)) >= 2
        ):
            return None

        # True cosine similarity = 1 - cosine_distance
        base_sim = max(0.0, min(1.0, 1.0 - dist_val))
        similarity = base_sim
        intent_tag = sec_type

        text_hits = sum(1 for t in query_terms if re.search(r"\b" + re.escape(t) + r"\b", doc_lower)) if query_terms else 0
        heading_hits = sum(1 for t in query_terms if re.search(r"\b" + re.escape(t) + r"\b", heading_lower)) if query_terms else 0

        # Suppress non-substantive citation lists, NIST DOI footers with only code lists,
        # withdrawn-control cross-pointers ("W: Moved to ..."), and dense control-ID indexes
        # unless the query explicitly matches an identifier/citation in that chunk.
        if not allow_references and not is_asking_references and text_hits == 0:
            cleaned_prose = re.sub(r"https?://\S+", " ", doc_txt)
            cleaned_prose = re.sub(
                r"\b[A-Z]{2,4}-\d+(?:\([^)]+\))?\b|\[[^\]]+\]|this publication is available free of charge from:|references:",
                " ",
                cleaned_prose,
                flags=re.IGNORECASE,
            )
            prose_words = re.findall(r"\b[a-z]{3,}\b", cleaned_prose.lower())
            code_tokens = re.findall(r"\b[A-Z]{2,4}-\d+(?:\([^)]+\))?\b|\[[^\]]+\]", doc_txt)
            is_withdrawn_stub = bool(re.match(r"^\s*W:\s*(?:Incorporated into|Moved to|Withdrawn)\b", doc_txt.strip(), re.IGNORECASE))
            if is_withdrawn_stub or len(prose_words) < 8 or (len(code_tokens) >= 4 and len(prose_words) < 15):
                return None

        # Content validation markers
        has_method_content = any(c in doc_lower for c in [
            "we propose", "architecture", "encoder", "decoder", "self-attention",
            "multi-head", "training", "optimizer", "dropout", "softmax", "positional encoding",
            "methodology", "protocol", "workflow", "algorithm",
        ])
        has_findings_content = any(c in doc_lower for c in [
            "bleu", "achieves", "outperforms", "table ", "state-of-the-art",
            "wmt 2014", "perplexity", "f1", "presented the transformer", "establish",
            "measured", "benchmark", "evaluation",
        ])
        has_limitation_content = any(c in doc_lower for c in [
            "restricted", "neighborhood of size r", "large inputs and outputs",
            "less sequential", "future", "complexity per layer", "drawback", "limitation",
        ])

        # Only apply intent-aware boosts when semantic similarity clears a safe floor (>= 0.20)
        # OR when semantic similarity >= 0.14 with explicit literal query-term matches in prose.
        allow_boost = base_sim >= 0.20 or (base_sim >= 0.14 and text_hits >= 1)
        if is_asking_metadata and sec_type == "metadata" and ("@" in doc_txt or "author" in doc_lower or "vaswani" in doc_lower):
            similarity = max(similarity, 0.72) if base_sim >= 0.05 else similarity
        elif allow_boost:
            boost = 0.0
            if wants_methodology and (sec_type in ("methodology", "architecture") or has_method_content):
                boost += 0.10 if sec_type in ("methodology", "architecture") else 0.06
                intent_tag = "methodology_match"

            if wants_findings and (sec_type in ("results", "experiments", "conclusion", "abstract") or has_findings_content):
                if sec_type in ("results", "conclusion", "abstract") and has_findings_content:
                    boost += 0.12
                elif sec_type in ("results", "experiments", "conclusion"):
                    boost += 0.08
                else:
                    boost += 0.06
                if not wants_methodology or sec_type in ("results", "conclusion", "abstract"):
                    intent_tag = "findings_match"

            if wants_architecture and (sec_type == "architecture" or "architecture" in doc_lower or "encoder" in doc_lower):
                boost += 0.10 if sec_type == "architecture" else 0.05

            if wants_limitations and (sec_type in ("discussion", "conclusion") or has_limitation_content):
                boost += 0.10 if has_limitation_content else 0.06

            if wants_objective and sec_type in ("abstract", "introduction"):
                boost += 0.06

            if heading_hits > 0:
                boost += min(0.10, 0.05 * heading_hits)

            if query_terms and text_hits > 0:
                boost += 0.08 * (text_hits / len(query_terms))

            similarity = min(1.0, base_sim + min(0.18, boost))

            # Down-rank raw numeric hyperparameter table grids so readable findings prose ranks first
            words_list = doc_txt.split()
            if len(words_list) > 15:
                num_tokens = sum(1 for w in words_list if re.match(r"^[\d.,()%×K\-+]+$", w))
                if (num_tokens / len(words_list)) > 0.30:
                    similarity = max(0.0, similarity - 0.18)

        return {
            "chunk_id": meta_dict.get("chunk_id", ""),
            "text": doc_txt,
            "doc_id": meta_dict.get("doc_id", ""),
            "doc_title": meta_dict.get("doc_title", "Document"),
            "page_number": int(meta_dict.get("page_number", 1)),
            "section_heading": meta_dict.get("section_heading", "General"),
            "section_type": sec_type,
            "base_similarity": round(base_sim, 4),
            "relevance_score": round(similarity, 4),
            "_intent_tag": intent_tag,
        }

    def _is_duplicate(chunk_id: str, txt: str, seen_ids: set[str], seen_texts: list[set[str]]) -> bool:
        if chunk_id and chunk_id in seen_ids:
            return True
        words = set(re.findall(r"[a-z0-9]{3,}", txt.lower()))
        for existing_words in seen_texts:
            if not words or not existing_words:
                continue
            overlap = len(words & existing_words) / max(1, min(len(words), len(existing_words)))
            if overlap >= 0.90:
                return True
        if chunk_id:
            seen_ids.add(chunk_id)
        seen_texts.append(words)
        return False

    candidates = []
    seen_ids: set[str] = set()
    seen_texts: list[set[str]] = []
    if res and res.get("documents") and res["documents"][0]:
        docs = res["documents"][0]
        metas = res["metadatas"][0] if res.get("metadatas") else []
        distances = res["distances"][0] if res.get("distances") else []

        for i in range(len(docs)):
            meta = metas[i] if i < len(metas) else {}
            dist = distances[i] if i < len(distances) else 1.0
            scored = _score_candidate(docs[i], meta, dist)
            if not scored:
                continue
            if _is_duplicate(scored["chunk_id"], docs[i], seen_ids, seen_texts):
                continue
            candidates.append(scored)

    # Probe exact technical codes/identifiers (e.g., AC-2, AU-9, TCVC-9) within doc_id so exact
    # terminology inside large multi-hundred-page specs is always retrievable alongside semantic search.
    identifier_terms = [
        tok for tok in re.findall(r"\b[A-Za-z]{1,8}[-_]\d+[A-Za-z0-9\-]*\b", query)
    ]
    if identifier_terms:
        emb_fn = get_embedding_function()
        q_vec = emb_fn([query])[0]
        for id_term in identifier_terms[:3]:
            try:
                get_kwargs = {
                    "where_document": {"$contains": id_term},
                    "limit": 8,
                    "include": ["documents", "metadatas", "embeddings"],
                }
                if doc_id:
                    get_kwargs["where"] = {"doc_id": doc_id}
                exact_res = coll.get(**get_kwargs)
                if exact_res and exact_res.get("documents"):
                    for j in range(len(exact_res["documents"])):
                        d_txt = exact_res["documents"][j]
                        m_dict = exact_res["metadatas"][j]
                        d_emb = exact_res["embeddings"][j] if exact_res.get("embeddings") is not None else None
                        if d_emb is not None:
                            dot = sum(float(a) * float(b) for a, b in zip(q_vec, d_emb))
                            nq = sum(float(a) * float(a) for a in q_vec) ** 0.5
                            nd = sum(float(b) * float(b) for b in d_emb) ** 0.5
                            cos_sim = dot / (nq * nd) if nq > 0 and nd > 0 else 0.25
                            dist_val = max(0.0, 1.0 - cos_sim)
                        else:
                            dist_val = 0.65
                        scored = _score_candidate(d_txt, m_dict, dist_val)
                        if scored and not _is_duplicate(scored["chunk_id"], d_txt, seen_ids, seen_texts):
                            scored["relevance_score"] = round(max(scored["relevance_score"], 0.45), 4)
                            candidates.append(scored)
            except Exception:
                pass

    # Probe intent target sections directly for methodology / findings / combined questions
    # so target evidence isn't missed when the prompt uses high-level meta-terms ('methodology', 'findings').
    if (wants_methodology or wants_findings) and doc_id:
        probe_groups = []
        if wants_methodology:
            probe_groups.append(["methodology", "architecture"])
        if wants_findings:
            probe_groups.append(["results", "conclusion", "abstract"])
        for target_types in probe_groups:
            try:
                sec_res = coll.query(
                    query_texts=[query],
                    n_results=10,
                    where={"$and": [{"doc_id": doc_id}, {"section_type": {"$in": target_types}}]},
                    include=["documents", "metadatas", "distances"],
                )
                if sec_res and sec_res.get("documents") and sec_res["documents"][0]:
                    for j in range(len(sec_res["documents"][0])):
                        d_txt = sec_res["documents"][0][j]
                        m_dict = sec_res["metadatas"][0][j]
                        dst = sec_res["distances"][0][j]
                        scored = _score_candidate(d_txt, m_dict, dst)
                        if scored and scored["relevance_score"] >= 0.22:
                            if not _is_duplicate(scored["chunk_id"], d_txt, seen_ids, seen_texts):
                                candidates.append(scored)
            except Exception:
                pass

    candidates.sort(key=lambda x: x["relevance_score"], reverse=True)

    # Balance top_k when both methodology and findings are requested
    if wants_methodology and wants_findings and len(candidates) > 1:
        selected = []
        used_ids = set()
        meth_pick = next((c for c in candidates if c["section_type"] in ("methodology", "architecture")), None)
        find_pick = next((c for c in candidates if c["section_type"] in ("results", "conclusion", "abstract")), None)
        for pick in (meth_pick, find_pick):
            if pick and pick["chunk_id"] not in used_ids and pick["relevance_score"] >= 0.20:
                selected.append(pick)
                used_ids.add(pick["chunk_id"])
        for c in candidates:
            if len(selected) >= top_k:
                break
            if c["chunk_id"] not in used_ids:
                selected.append(c)
                used_ids.add(c["chunk_id"])
        final = selected[:top_k]
    else:
        final = candidates[:top_k]

    for item in final:
        item.pop("_intent_tag", None)
    return final
