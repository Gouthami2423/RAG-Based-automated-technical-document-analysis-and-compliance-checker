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
from pathlib import Path
from datetime import datetime, timezone

import pymupdf

from backend.config import (
    BASE_DIR,
    EXTRACTED_DATA_DIR,
    REVISIONS_DIR,
    RESEARCH_PAPERS_DIR,
    TECHNICAL_DOCS_DIR,
    UPLOAD_DIR,
)
from backend.models.schemas import PageContent, DocumentDetail, DocumentSummary

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────
# EXTRACT: Open PDF → read pages → persist as JSON
# ─────────────────────────────────────────────────────────────

def extract_pdf_text(
    file_path: Path,
    doc_id: str,
    original_filename: str,
    file_size: int,
    document_type: str,
) -> DocumentDetail:
    """
    Extract text from every page of a PDF and persist results.

    Flow:
      1. Open PDF with PyMuPDF
      2. Loop through every page
      3. Extract text, count chars and words
      4. Detect image-only pages
      5. Build structured data
      6. Save as JSON to extracted_data/
      7. Return DocumentDetail object

    Args:
        file_path:          Absolute path to the saved PDF file
        doc_id:             UUID assigned to this document
        original_filename:  User's original filename (for display)
        file_size:          File size in bytes
        document_type:      "research_paper" or "technical_document"

    Returns:
        DocumentDetail with all pages populated

    Raises:
        ValueError:   If PyMuPDF cannot open the file
        RuntimeError: On unexpected extraction failure
    """
    logger.info(f"Beginning extraction → '{original_filename}'  id={doc_id}")

    # ── Open the PDF ──────────────────────────────────────────
    try:
        # pymupdf.open() raises fitz.FileDataError if file is invalid/corrupt
        doc = pymupdf.open(str(file_path))
    except Exception as exc:
        logger.error(f"Cannot open PDF '{original_filename}': {exc}")
        raise ValueError(f"Cannot open file as a valid PDF: {exc}") from exc

    # ── Extract page by page ──────────────────────────────────
    pages_data: list[PageContent] = []
    total_chars = 0
    total_words = 0

    try:
        total_pages = len(doc)
        logger.info(f"  → {total_pages} page(s) found")

        for idx in range(total_pages):
            page_number = idx + 1          # convert 0-indexed to 1-indexed

            page = doc[idx]

            # get_text("text") returns a plain-text string.
            # Other modes: "blocks" (text with bounding boxes),
            #              "html"   (HTML representation),
            #              "dict"   (full detail dictionary)
            raw_text = page.get_text("text")
            text     = raw_text.strip()

            char_count = len(text)
            word_count = len(text.split()) if text else 0

            # Heuristic: fewer than 20 characters almost certainly means
            # the page has no readable text layer (scanned image).
            has_text = char_count >= 20

            if not has_text:
                logger.warning(
                    f"  → Page {page_number}: appears image-only "
                    f"({char_count} chars extracted)"
                )
                display_text = (
                    f"[Page {page_number} — This page appears to be image-only "
                    f"or contains no extractable text. "
                    f"OCR support will be added in a future module.]"
                )
            else:
                display_text = text

            pages_data.append(PageContent(
                page_number=page_number,
                text=display_text,
                char_count=char_count,
                word_count=word_count,
                has_text=has_text,
            ))

            total_chars += char_count
            total_words += word_count

    finally:
        doc.close()   # always release file handle

    logger.info(
        f"  → Extraction done: {len(pages_data)} pages, "
        f"{total_words:,} words, {total_chars:,} chars"
    )

    # ── Build DocumentDetail ──────────────────────────────────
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
        status="processed",
        pages=pages_data,
    )

    # ── Persist to JSON ───────────────────────────────────────
    # model_dump() converts the Pydantic model → plain Python dict
    # This dict is JSON-serializable so we can write it to disk.
    json_path = EXTRACTED_DATA_DIR / f"{doc_id}.json"
    with open(json_path, "w", encoding="utf-8") as fh:
        json.dump(document.model_dump(), fh, ensure_ascii=False, indent=2)

    logger.info(f"  → Saved to {json_path.name}")
    return document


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
    processed   = [d for d in all_docs if d.status == "processed"]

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

    # Delete all identified files
    deleted_count = 0
    for file_path in set(files_to_delete):
        try:
            if file_path.exists() and file_path.is_file():
                file_path.unlink()
                deleted_count += 1
                logger.info(f"Deleted document asset: {file_path.name}")
        except Exception as exc:
            logger.error(f"Error deleting file '{file_path}': {exc}")

    # 5. ChromaDB vector embeddings cleanup (if ChromaDB exists/is active)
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
        logger.debug(f"ChromaDB cleanup skipped or not active: {chroma_exc}")

    logger.info(f"Document '{clean_id}' successfully deleted ({deleted_count} files removed).")
    return True

