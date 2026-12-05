"""
=============================================================
  PDF SERVICE  —  backend/services/pdf_service.py
=============================================================

📚 WHAT IS PyMuPDF?
   PyMuPDF (imported as "pymupdf") is a Python wrapper for
   MuPDF — one of the world's fastest, most accurate PDF
   rendering and parsing libraries.
   
   It can: open PDFs, extract text, extract images, render
   pages to pictures, create/edit PDFs.

📚 HOW DOES PDF TEXT EXTRACTION WORK?
   A PDF is NOT a text file. Internally it stores:
     • Each character as an object with x,y coordinates
     • Font references (embedded or external)
     • Images as compressed binary data
     • Page layout instructions
   
   PyMuPDF reconstructs readable text by:
     1. Reading all character objects on a page
     2. Sorting them by position (top→bottom, left→right)
     3. Grouping into words, lines, and paragraphs
     4. Returning the reconstructed text string
   
   ⚠️  SCANNED PDFs (image-only): If a PDF was created by
   scanning paper documents, there is no text layer — only
   images. PyMuPDF cannot extract text from these without
   OCR (Optical Character Recognition). We detect and flag
   these pages. OCR support is a future module.

📚 WHAT IS A SERVICE LAYER?
   "Service" = business logic, separate from HTTP handling.
   The router just handles HTTP (parse request, send response).
   The service does the actual WORK (open PDF, extract text).
   
   Benefits:
     • Logic is reusable (call from multiple endpoints)
     • Easy to unit test (no HTTP layer needed)
     • Clean separation of concerns

📚 WHAT IS JSON PERSISTENCE (our "database" for Module 1)?
   We store extracted document data as JSON files:
     extracted_data/
       {uuid}.json    ← one file per document
   
   This is intentionally simple. In Module 3 we'll add ChromaDB
   for vector storage. A proper relational DB may come later.
   JSON is perfect for now: human-readable, no server needed.

📚 VIVA QUESTION: "What's the difference between char_count and
   word_count, and why do we need both?"
   char_count measures raw data volume (useful for chunk sizing
   in Module 2). word_count is more intuitive for humans and
   gives a rough reading time estimate. Both appear on the UI.
=============================================================
"""

import json
import logging
import os
import re
from pathlib import Path
from datetime import datetime, timezone

import pymupdf
try:
    import docx
except ImportError:
    docx = None

try:
    from bs4 import BeautifulSoup
except ImportError:
    BeautifulSoup = None

from backend.config import (
    BASE_DIR,
    EXTRACTED_DATA_DIR,
    REVISIONS_DIR,
    RESEARCH_PAPERS_DIR,
    TECHNICAL_DOCS_DIR,
    UPLOAD_DIR,
)
from backend.models.schemas import PageContent, DocumentDetail, DocumentSummary
from backend.services.chroma_service import index_document_in_chroma, delete_from_chroma

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────
# FORMAT-SPECIFIC TEXT EXTRACTORS (PDF, DOCX, TXT, HTML)
# ─────────────────────────────────────────────────────────────

def _extract_pdf_pages(file_path: Path, original_filename: str) -> list[PageContent]:
    """Extract text page-by-page from PDF using PyMuPDF."""
    try:
        doc = pymupdf.open(str(file_path))
    except Exception as exc:
        logger.error(f"Cannot open PDF '{original_filename}': {exc}")
        raise ValueError(f"Cannot open file as a valid PDF: {exc}") from exc

    pages_data: list[PageContent] = []
    try:
        total_pages = len(doc)
        logger.info(f"PyMuPDF found {total_pages} page(s) in '{original_filename}'")
        for idx in range(total_pages):
            page_number = idx + 1
            try:
                page = doc[idx]
                raw_text = page.get_text("text") or ""
                text = raw_text.strip()
                char_count = len(text)
                word_count = len(text.split()) if text else 0
                has_text = char_count >= 20 or word_count >= 4

                if not has_text:
                    display_text = (
                        f"[Page {page_number} — This page appears to be image-only "
                        f"or contains no extractable text.]"
                    )
                else:
                    display_text = text
            except Exception as page_exc:
                logger.warning(f"Page {page_number} extraction failed in '{original_filename}': {page_exc}")
                char_count = 0
                word_count = 0
                has_text = False
                display_text = f"[Page {page_number} — Page text extraction failed: {page_exc}]"

            pages_data.append(PageContent(
                page_number=page_number,
                text=display_text,
                char_count=char_count,
                word_count=word_count,
                has_text=has_text,
            ))
    finally:
        doc.close()
    return pages_data


def _paginate_text_blocks(blocks: list[str], words_per_page: int = 350) -> list[PageContent]:
    """Helper to group sequential paragraphs/blocks into paginated units."""
    if not blocks:
        return [PageContent(page_number=1, text="[Empty Document]", char_count=0, word_count=0, has_text=False)]

    pages_data: list[PageContent] = []
    current_page_blocks: list[str] = []
    current_words = 0
    page_num = 1

    for block in blocks:
        block_clean = block.strip()
        if not block_clean:
            continue
        b_words = len(block_clean.split())

        if current_words + b_words > words_per_page and current_page_blocks:
            page_text = "\n\n".join(current_page_blocks)
            pages_data.append(PageContent(
                page_number=page_num,
                text=page_text,
                char_count=len(page_text),
                word_count=len(page_text.split()),
                has_text=len(page_text) >= 10,
            ))
            page_num += 1
            current_page_blocks = [block_clean]
            current_words = b_words
        else:
            current_page_blocks.append(block_clean)
            current_words += b_words

    if current_page_blocks:
        page_text = "\n\n".join(current_page_blocks)
        pages_data.append(PageContent(
            page_number=page_num,
            text=page_text,
            char_count=len(page_text),
            word_count=len(page_text.split()),
            has_text=len(page_text) >= 10,
        ))

    return pages_data


def _extract_docx_pages(file_path: Path, original_filename: str) -> list[PageContent]:
    """Extract text from Word .docx file using python-docx."""
    if docx is None:
        raise RuntimeError("python-docx is not installed.")

    try:
        doc = docx.Document(str(file_path))
    except Exception as exc:
        logger.error(f"Cannot open DOCX '{original_filename}': {exc}")
        raise ValueError(f"Cannot open file as a valid Word document: {exc}") from exc

    blocks = []
    for p in doc.paragraphs:
        txt = p.text.strip()
        if txt:
            blocks.append(txt)

    for table in doc.tables:
        for row in table.rows:
            row_vals = [c.text.strip() for c in row.cells if c.text.strip()]
            if row_vals:
                blocks.append(" | ".join(row_vals))

    return _paginate_text_blocks(blocks, words_per_page=350)


def _extract_txt_pages(file_path: Path, original_filename: str) -> list[PageContent]:
    """Extract text from plain text .txt file."""
    try:
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                content = f.read()
        except UnicodeDecodeError:
            with open(file_path, "r", encoding="latin-1", errors="replace") as f:
                content = f.read()
    except Exception as exc:
        logger.error(f"Cannot open TXT '{original_filename}': {exc}")
        raise ValueError(f"Cannot open file as text: {exc}") from exc

    paras = [p.strip() for p in content.split("\n\n") if p.strip()]
    if not paras:
        paras = [line.strip() for line in content.split("\n") if line.strip()]

    return _paginate_text_blocks(paras, words_per_page=350)


def _extract_html_pages(file_path: Path, original_filename: str) -> list[PageContent]:
    """Extract clean text from HTML file using BeautifulSoup."""
    try:
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                raw_html = f.read()
        except UnicodeDecodeError:
            with open(file_path, "r", encoding="latin-1", errors="replace") as f:
                raw_html = f.read()
    except Exception as exc:
        logger.error(f"Cannot open HTML '{original_filename}': {exc}")
        raise ValueError(f"Cannot open file as HTML: {exc}") from exc

    if BeautifulSoup:
        soup = BeautifulSoup(raw_html, "html.parser")
        # Remove unwanted tags
        for element in soup(["script", "style", "noscript", "svg", "nav", "footer"]):
            element.decompose()

        blocks = []
        # Find headers and paragraphs in order
        for tag in soup.find_all(["h1", "h2", "h3", "h4", "h5", "h6", "p", "li", "td", "th"]):
            t = tag.get_text().strip()
            if t and len(t) > 3:
                blocks.append(t)

        if not blocks:
            # Fallback to general get_text
            clean_text = soup.get_text(separator="\n\n").strip()
            blocks = [b.strip() for b in clean_text.split("\n\n") if b.strip()]
    else:
        # Fallback regex strip
        clean_text = re.sub(r"<[^>]+>", " ", raw_html)
        blocks = [b.strip() for b in clean_text.split("\n") if b.strip()]

    return _paginate_text_blocks(blocks, words_per_page=350)


# ─────────────────────────────────────────────────────────────
# UNIFIED EXTRACTION: Dispatches based on file format
# ─────────────────────────────────────────────────────────────

def extract_document_text(
    file_path: Path,
    doc_id: str,
    original_filename: str,
    file_size: int,
    document_type: str = "research_paper",
    index_chroma: bool = False,
    status: str = "Uploaded - Pending Analysis",
) -> DocumentDetail:
    """
    Extract text from any supported format (PDF, DOCX, TXT, HTML),
    persist structured JSON, and optionally index embeddings in ChromaDB.
    """
    ext = file_path.suffix.lower()
    logger.info(f"Extracting document → '{original_filename}' ({ext}) id={doc_id}")

    if ext == ".pdf":
        pages_data = _extract_pdf_pages(file_path, original_filename)
    elif ext == ".docx":
        pages_data = _extract_docx_pages(file_path, original_filename)
    elif ext == ".txt":
        pages_data = _extract_txt_pages(file_path, original_filename)
    elif ext in {".html", ".htm"}:
        pages_data = _extract_html_pages(file_path, original_filename)
    else:
        raise ValueError(f"Unsupported file format: {ext}. Allowed: .pdf, .docx, .txt, .html, .htm")

    total_chars = sum(p.char_count for p in pages_data)
    total_words = sum(p.word_count for p in pages_data)
    extracted_pages = sum(1 for p in pages_data if p.has_text)
    failed_pages = len(pages_data) - extracted_pages
    upload_time = datetime.now(timezone.utc).isoformat()

    document = DocumentDetail(
        id=doc_id,
        original_filename=original_filename,
        file_size_bytes=file_size,
        total_pages=len(pages_data),
        total_chars=total_chars,
        total_words=total_words,
        upload_time=upload_time,
        document_type=document_type,
        status=status,
        pages=pages_data,
        extracted_pages=extracted_pages,
        failed_pages=failed_pages,
        chunks_created=0,
        embeddings_generated=0,
        vectors_stored=0,
    )

    # Persist JSON
    json_path = EXTRACTED_DATA_DIR / f"{doc_id}.json"
    with open(json_path, "w", encoding="utf-8") as fh:
        json.dump(document.model_dump(), fh, ensure_ascii=False, indent=2)

    logger.info(f"Extracted {len(pages_data)} sections/pages from '{original_filename}' → saved {json_path.name}")

    # Index into ChromaDB vector store
    if index_chroma:
        try:
            index_document_in_chroma(doc_id, original_filename, pages_data)
        except Exception as chroma_err:
            logger.error(f"ChromaDB indexing error on {doc_id}: {chroma_err}")

    return document


def update_document_status(doc_id: str, new_status: str) -> bool:
    """Update status field of a document JSON."""
    return update_document_indexing_metrics(doc_id, new_status=new_status)


def update_document_indexing_metrics(
    doc_id: str,
    new_status: str | None = None,
    metrics: dict | None = None,
) -> bool:
    """Update status and extraction/indexing telemetry fields in document JSON."""
    json_path = EXTRACTED_DATA_DIR / f"{doc_id}.json"
    if not json_path.exists():
        return False
    try:
        with open(json_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if new_status is not None:
            data["status"] = new_status
        if metrics:
            for key in (
                "extracted_pages",
                "failed_pages",
                "chunks_created",
                "embeddings_generated",
                "vectors_stored",
            ):
                if key in metrics and metrics[key] is not None:
                    data[key] = int(metrics[key])
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        return True
    except Exception as exc:
        logger.error(f"Failed to update document {doc_id} metrics/status: {exc}")
        return False


# Alias for backward compatibility
extract_pdf_text = extract_document_text


# ─────────────────────────────────────────────────────────────
# LOAD: Read a single document from JSON storage
# ─────────────────────────────────────────────────────────────

def load_document(doc_id: str) -> DocumentDetail | None:
    """
    Load a previously extracted document (with all page text).

    Args:
        doc_id: UUID of the document

    Returns:
        DocumentDetail if found, None otherwise
    """
    json_path = EXTRACTED_DATA_DIR / f"{doc_id}.json"
    if not json_path.exists():
        return None

    with open(json_path, "r", encoding="utf-8") as fh:
        data = json.load(fh)

    return DocumentDetail(**data)


# ─────────────────────────────────────────────────────────────
# LIST: Return lightweight summaries of all documents
# ─────────────────────────────────────────────────────────────

def load_all_documents() -> list[DocumentSummary]:
    """
    Load metadata for all documents (no page content).
    Returns newest documents first.

    Why no page content? Because returning full text for 50
    documents in one API call could mean hundreds of MB.
    The list view only needs metadata.
    """
    summaries: list[DocumentSummary] = []

    for json_file in EXTRACTED_DATA_DIR.glob("*.json"):
        if json_file.name.endswith("_analysis.json") or json_file.name.endswith("_compliance.json"):
            continue
        try:
            with open(json_file, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            summaries.append(DocumentSummary(
                id=data["id"],
                original_filename=data["original_filename"],
                file_size_bytes=data["file_size_bytes"],
                total_pages=data["total_pages"],
                total_words=data["total_words"],
                upload_time=data["upload_time"],
                document_type=data["document_type"],
                status=data["status"],
                extracted_pages=data.get("extracted_pages"),
                failed_pages=data.get("failed_pages"),
                chunks_created=data.get("chunks_created"),
                embeddings_generated=data.get("embeddings_generated"),
                vectors_stored=data.get("vectors_stored"),
            ))
        except Exception as exc:
            logger.error(f"Could not load {json_file.name}: {exc}")

    # Sort newest first using ISO 8601 string comparison (works correctly)
    summaries.sort(key=lambda d: d.upload_time, reverse=True)
    return summaries


# ─────────────────────────────────────────────────────────────
# STATS: Aggregate counts for the dashboard
# ─────────────────────────────────────────────────────────────

def compute_stats() -> dict:
    """
    Compute aggregate statistics across all stored documents.
    Returns a dict matching StatsResponse schema fields.
    """
    all_docs = load_all_documents()

    research    = [d for d in all_docs if d.document_type == "research_paper"]
    technical   = [d for d in all_docs if d.document_type == "technical_document"]
    processed   = [d for d in all_docs if d.status in {"Completed", "Indexed", "processed"}]

    return {
        "total_documents":       len(all_docs),
        "research_papers":       len(research),
        "technical_documents":   len(technical),
        "processed_documents":   len(processed),
        "total_pages_extracted": sum(d.total_pages for d in all_docs),
        "total_words_extracted": sum(d.total_words for d in all_docs),
    }


# ─────────────────────────────────────────────────────────────
# DELETE: Remove document files, extracted data, and vectors
# ─────────────────────────────────────────────────────────────

def delete_document(doc_id: str) -> bool:
    """
    Permanently delete a document and its associated data:
      1. Original uploaded PDF from uploads/
      2. Categorized PDF copy in reference_documents/
      3. Extracted text JSON and any cached analysis/compliance data
      4. Any generated revision artifacts
      5. Associated vector embeddings in ChromaDB (if ChromaDB exists)

    Ensures other documents and their embeddings are strictly untouched.

    Args:
        doc_id: UUID of the document to delete

    Returns:
        True if the document existed and was deleted, False if not found.
    """
    if not doc_id or not isinstance(doc_id, str):
        return False

    clean_id = doc_id.strip()
    if "/" in clean_id or "\\" in clean_id or ".." in clean_id:
        logger.warning(f"Invalid characters in document ID for deletion: '{doc_id}'")
        return False

    primary_json = EXTRACTED_DATA_DIR / f"{clean_id}.json"
    files_to_delete: list[Path] = []

    # 1. Primary metadata and page text
    if primary_json.is_file():
        files_to_delete.append(primary_json)

    # 2. Cached analysis or compliance reports for this document
    for cached_file in EXTRACTED_DATA_DIR.glob(f"{clean_id}_*.json"):
        if cached_file.is_file():
            files_to_delete.append(cached_file)

    # 3. Original and categorized PDFs (e.g. {clean_id}_{safe_name}.pdf)
    for p in UPLOAD_DIR.glob(f"{clean_id}*"):
        if p.is_file():
            files_to_delete.append(p)

    for p in RESEARCH_PAPERS_DIR.glob(f"{clean_id}*"):
        if p.is_file():
            files_to_delete.append(p)

    for p in TECHNICAL_DOCS_DIR.glob(f"{clean_id}*"):
        if p.is_file():
            files_to_delete.append(p)

    # 4. Revisions
    short_id = clean_id[:8]
    for p in REVISIONS_DIR.glob(f"{clean_id}*"):
        if p.is_file():
            files_to_delete.append(p)
    if short_id:
        for p in REVISIONS_DIR.glob(f"Revised_{short_id}*"):
            if p.is_file():
                files_to_delete.append(p)

    # If neither primary JSON nor any files were found, the document doesn't exist
    if not files_to_delete:
        logger.warning(f"No document assets found to delete for ID '{clean_id}'")
        return False

    # Delete all identified files and track any OS errors
    deleted_count = 0
    failed_deletes: list[str] = []
    for file_path in set(files_to_delete):
        try:
            if file_path.exists() and file_path.is_file():
                file_path.unlink()
                deleted_count += 1
                logger.info(f"Deleted document asset: {file_path.name}")
        except Exception as exc:
            logger.error(f"Error deleting file '{file_path}': {exc}")
            failed_deletes.append(f"{file_path.name}: {exc}")

    # 5. ChromaDB vector embeddings cleanup (via active singleton + persistent scan)
    try:
        delete_from_chroma(clean_id)
    except Exception as chroma_exc:
        logger.debug(f"Singleton ChromaDB cleanup notice: {chroma_exc}")

    try:
        import chromadb
        for chroma_dir in [BASE_DIR / "chroma_db", BASE_DIR / "vector_db", BASE_DIR / "data" / "chroma"]:
            if chroma_dir.exists():
                client = chromadb.PersistentClient(path=str(chroma_dir))
                for collection in client.list_collections():
                    try:
                        collection.delete(where={"doc_id": clean_id})
                    except Exception:
                        pass
                    try:
                        collection.delete(where={"document_id": clean_id})
                    except Exception:
                        pass
        logger.info(f"ChromaDB cleanup executed for doc_id='{clean_id}'")
    except Exception as chroma_exc:
        logger.warning(f"ChromaDB cleanup error for '{clean_id}': {chroma_exc}")

    if failed_deletes or primary_json.exists():
        raise RuntimeError(f"Failed to delete all assets for '{clean_id}': {'; '.join(failed_deletes) or 'primary metadata remains'}")

    logger.info(f"Document '{clean_id}' successfully deleted ({deleted_count} files removed).")
    return True

