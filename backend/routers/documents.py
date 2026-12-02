"""
=============================================================
  DOCUMENTS ROUTER  —  backend/routers/documents.py
=============================================================

📚 WHAT IS A ROUTER?
   An APIRouter groups related HTTP endpoints into one file.
   We import it in main.py and "include" it with a prefix.
   This keeps main.py clean and makes the codebase modular.

📚 WHAT HAPPENS DURING A PDF UPLOAD?
   1. Browser sends multipart/form-data POST request
   2. FastAPI receives the file as an UploadFile object
   3. We validate: is it a PDF? Is it small enough? Is it real?
   4. We generate a unique UUID for this document
   5. We save the file to disk (uploads/ and type-specific folder)
   6. We call pdf_service.extract_pdf_text() → extracts all pages
   7. The service saves a JSON file with all extracted data
   8. We return a JSON response to the browser

📚 WHAT IS multipart/form-data?
   When uploading a file, browsers cannot send it as plain JSON.
   Instead they use multipart/form-data encoding — a format that
   can include both binary file content AND text fields together.
   FastAPI handles decoding this automatically with UploadFile.

📚 VIVA QUESTION: "What HTTP status codes do you use?"
   200 OK           — successful GET
   201 Created      — successful POST that creates a resource
   400 Bad Request  — client sent invalid data
   404 Not Found    — requested resource doesn't exist
   413 Payload Too Large — file too big
   422 Unprocessable Entity — file is not a valid PDF
   500 Internal Server Error — unexpected server problem
=============================================================
"""

import logging
import shutil
from pathlib import Path

from fastapi import APIRouter, File, Form, HTTPException, UploadFile, status

from backend.config import (
    ALLOWED_DOC_TYPES,
    MAX_FILE_SIZE_BYTES,
    MAX_FILE_SIZE_MB,
    RESEARCH_PAPERS_DIR,
    TECHNICAL_DOCS_DIR,
    UPLOAD_DIR,
)
from backend.models.schemas import (
    DocumentDetail,
    DocumentSummary,
    PageContent,
    UploadResponse,
)
from backend.services.pdf_service import (
    delete_document,
    extract_document_text,
    extract_pdf_text,
    load_all_documents,
    load_document,
    update_document_status,
)
from backend.services.chroma_service import get_document_chunk_count, index_document_in_chroma
from backend.services.analysis_service import analyze_technical_document, evaluate_compliance
from backend.utils.file_utils import (
    generate_document_id,
    get_stored_filename,
    is_valid_extension,
    is_valid_pdf,
)

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────────
# Create the router. prefix and tags are applied in main.py.
# ─────────────────────────────────────────────────────────────
router = APIRouter()


# ─────────────────────────────────────────────────────────────
# ENDPOINT: Upload a document
# POST /api/documents/upload
# ─────────────────────────────────────────────────────────────
@router.post(
    "/documents/upload",
    response_model=UploadResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload and process a PDF document",
)
async def upload_document(
    file: UploadFile = File(..., description="PDF file to upload"),
    document_type: str = Form(
        default="research_paper",
        description="'research_paper' or 'technical_document'",
    ),
):
    """
    Upload a PDF file, extract its text page-by-page, and store results.

    The upload workflow:
      1. Validate file type (PDF extension + magic bytes check)
      2. Validate file size (≤ MAX_FILE_SIZE_MB)
      3. Validate document_type is in allowed types
      4. Generate unique document ID
      5. Save file to uploads/ and type-specific folder
      6. Extract text using PyMuPDF
      7. Persist extraction as JSON
      8. Return document summary
    """
    # ── Basic validation ──────────────────────────────────────
    if not file or not file.filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No file provided. Please select a PDF file.",
        )

    original_filename = file.filename

    # Validate document type
    if document_type not in ALLOWED_DOC_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid document type '{document_type}'. "
                   f"Must be one of: {', '.join(ALLOWED_DOC_TYPES)}",
        )

    # Validate allowed extensions (.pdf, .docx, .txt, .html, .htm)
    if not is_valid_extension(original_filename):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file format. Supported formats: .pdf, .docx, .txt, .html, .htm. "
                   f"File '{original_filename}' is not supported.",
        )

    # ── Read file content ─────────────────────────────────────
    # We read the entire file into memory to:
    #   1. Check the file size
    #   2. Check magic bytes / content integrity
    #   3. Write it to disk
    try:
        file_content = await file.read()
    except Exception as exc:
        logger.error(f"Failed to read uploaded file: {exc}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Failed to read the uploaded file. Please try again.",
        )

    file_size = len(file_content)

    # Validate file size
    if file_size == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The uploaded file is empty.",
        )

    if file_size > MAX_FILE_SIZE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=(
                f"File size {file_size / 1_048_576:.1f} MB exceeds the "
                f"{MAX_FILE_SIZE_MB} MB limit."
            ),
        )

    # Validate file signature by format
    ext = Path(original_filename).suffix.lower()
    if ext == ".pdf" and not file_content.startswith(b"%PDF"):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="The file does not appear to be a valid PDF. Please upload a genuine PDF document.",
        )
    elif ext == ".docx" and not file_content.startswith(b"PK"):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="The file does not appear to be a valid Word document (.docx).",
        )

    # ── Generate document ID and filenames ────────────────────
    doc_id = generate_document_id()
    stored_filename = get_stored_filename(doc_id, original_filename)

    # ── Determine save directory ──────────────────────────────
    if document_type == "research_paper":
        type_dir = RESEARCH_PAPERS_DIR
    else:
        type_dir = TECHNICAL_DOCS_DIR

    # ── Save files ────────────────────────────────────────────
    upload_path = UPLOAD_DIR / stored_filename
    type_path = type_dir / stored_filename

    try:
        # Save to uploads/ (primary storage)
        with open(upload_path, "wb") as fh:
            fh.write(file_content)

        # Copy to type-specific directory (reference_documents/)
        shutil.copy2(upload_path, type_path)

        logger.info(
            f"Saved '{original_filename}' → {upload_path.name} "
            f"({file_size:,} bytes, type={document_type})"
        )

    except OSError as exc:
        logger.error(f"Failed to save file: {exc}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to save the uploaded file. Please try again.",
        )

    # ── Extract text page-by-page ──────────────────────────────
    try:
        document_detail = extract_document_text(
            file_path=upload_path,
            doc_id=doc_id,
            original_filename=original_filename,
            file_size=file_size,
            document_type=document_type,
            index_chroma=False,
            status="Uploaded - Pending Analysis",
        )

        # Build a lightweight summary for the response
        summary = DocumentSummary(
            id=document_detail.id,
            original_filename=document_detail.original_filename,
            file_size_bytes=document_detail.file_size_bytes,
            total_pages=document_detail.total_pages,
            total_words=document_detail.total_words,
            upload_time=document_detail.upload_time,
            document_type=document_detail.document_type,
            status=document_detail.status,
        )

        logger.info(
            f"Upload complete: '{original_filename}' — "
            f"{document_detail.total_pages} pages, "
            f"{document_detail.total_words:,} words"
        )

        return UploadResponse(
            success=True,
            message=(
                f"'{original_filename}' uploaded successfully. "
                f"{document_detail.total_pages} pages extracted. Ready for analysis."
            ),
            document=summary,
        )

    except ValueError as exc:
        # PDF could not be parsed — it may be corrupt or encrypted
        logger.error(f"PDF extraction failed for '{original_filename}': {exc}")
        # Clean up the saved file since processing failed
        upload_path.unlink(missing_ok=True)
        type_path.unlink(missing_ok=True)
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        )

    except Exception as exc:
        logger.error(f"Unexpected error processing '{original_filename}': {exc}")
        upload_path.unlink(missing_ok=True)
        type_path.unlink(missing_ok=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred during document processing.",
        )


# ─────────────────────────────────────────────────────────────
# ENDPOINT: List all documents
# GET /api/documents
# ─────────────────────────────────────────────────────────────
@router.get(
    "/documents",
    response_model=list[DocumentSummary],
    summary="List all uploaded documents",
)
async def list_documents():
    """
    Return metadata for all uploaded documents (no page content).
    Documents are sorted newest first.

    Why no page content? A document with 100 pages might contain
    100,000+ words. Returning all that for a list view would be
    very slow. We only return metadata here; full content is
    retrieved per-document via GET /documents/{id}.
    """
    documents = load_all_documents()
    logger.debug(f"Listing {len(documents)} documents")
    return documents


# ─────────────────────────────────────────────────────────────
# ENDPOINT: Get a single document with all pages
# GET /api/documents/{document_id}
# ─────────────────────────────────────────────────────────────
@router.get(
    "/documents/{document_id}",
    response_model=DocumentDetail,
    summary="Get a document with all extracted page content",
)
async def get_document(document_id: str):
    """
    Return full document details including extracted text for every page.

    Args:
        document_id: UUID of the document (from the upload response)

    Returns:
        DocumentDetail with all page content
    """
    document = load_document(document_id)
    if document is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document '{document_id}' not found.",
        )
    return document


# ─────────────────────────────────────────────────────────────
# ENDPOINT: Get a single page from a document
# GET /api/documents/{document_id}/pages/{page_number}
# ─────────────────────────────────────────────────────────────
@router.get(
    "/documents/{document_id}/pages/{page_number}",
    response_model=PageContent,
    summary="Get extracted content for a specific page",
)
async def get_document_page(document_id: str, page_number: int):
    """
    Return extracted text and metadata for one specific page.

    Args:
        document_id: UUID of the document
        page_number: 1-indexed page number

    Returns:
        PageContent with text, word count, char count, has_text flag
    """
    if page_number < 1:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Page number must be 1 or greater.",
        )

    document = load_document(document_id)
    if document is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document '{document_id}' not found.",
        )

    # Find the page — pages are stored 1-indexed in the JSON
    page = next(
        (p for p in document.pages if p.page_number == page_number),
        None,
    )

    if page is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=(
                f"Page {page_number} not found in document '{document_id}'. "
                f"This document has {document.total_pages} pages."
            ),
        )

    return page


# ─────────────────────────────────────────────────────────────
# ENDPOINT: Delete a document and all associated data
# DELETE /api/documents/{document_id}
# ─────────────────────────────────────────────────────────────
@router.delete(
    "/documents/{document_id}",
    summary="Delete a document and all its associated files and data",
    status_code=status.HTTP_200_OK,
)
async def delete_document_endpoint(document_id: str):
    """
    Permanently delete a document by ID:
      - Removes original PDF and categorized copies
      - Removes extracted text JSON and cached analysis/compliance
      - Removes generated revision artifacts
      - Cleans up vector embeddings from ChromaDB (if ChromaDB exists)
      - Keeps other documents strictly untouched
    """
    logger.info(f"Received request to delete document: '{document_id}'")
    try:
        success = delete_document(document_id)
    except Exception as exc:
        logger.error(f"Document deletion failed for '{document_id}': {exc}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to delete document '{document_id}': {exc}",
        )

    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document '{document_id}' not found.",
        )

    remaining_chunks = get_document_chunk_count(document_id)
    return {
        "success": True,
        "deleted": True,
        "id": document_id,
        "remaining_vectors": remaining_chunks,
        "message": f"Document '{document_id}' and all associated assets deleted successfully.",
    }


# ─────────────────────────────────────────────────────────────
# ENDPOINT: Start Analysis for a single document
# POST /api/documents/{document_id}/start-analysis
# ─────────────────────────────────────────────────────────────
@router.post(
    "/documents/{document_id}/start-analysis",
    summary="Chunk text, index ChromaDB embeddings, run technical & compliance analysis",
)
async def start_single_document_analysis(document_id: str):
    """
    Execute full RAG processing pipeline:
      1. Load extracted document
      2. Split text into chunks & compute 384-dim embeddings
      3. Index chunks into ChromaDB persistent collection
      4. Run deep technical inspection (inconsistencies, missing info, unsupported claims)
      5. Run standards compliance evaluation (REQ-01 to REQ-05)
      6. Update status to 'Completed' (or report clear indexing error)
    """
    doc = load_document(document_id)
    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document '{document_id}' not found.",
        )

    logger.info(f"Starting analysis for document: '{doc.original_filename}' ({document_id})")

    # 1. Chunk and index into ChromaDB
    indexing_error = None
    try:
        indexed_chunks = index_document_in_chroma(
            doc.id,
            doc.original_filename,
            doc.pages,
            file_type=Path(doc.original_filename).suffix.lstrip(".").lower() or "pdf",
            document_type=doc.document_type,
        )
    except Exception as exc:
        logger.error(f"Failed to index {document_id} into ChromaDB: {exc}")
        indexed_chunks = 0
        indexing_error = str(exc)

    # 2. Run technical analysis
    analysis_report = analyze_technical_document(document_id)

    # 3. Run compliance evaluation
    compliance_report = evaluate_compliance(document_id)

    # 4. Update status accurately based on indexing outcome
    if indexing_error or indexed_chunks == 0:
        final_status = "Extracted - Indexing Failed"
    else:
        final_status = "Completed"
    update_document_status(document_id, final_status)

    return {
        "success": indexing_error is None,
        "document_id": document_id,
        "filename": doc.original_filename,
        "status": final_status,
        "indexed_chunks": indexed_chunks,
        "indexing_error": indexing_error,
        "analysis": analysis_report,
        "compliance": compliance_report,
    }


# ─────────────────────────────────────────────────────────────
# ENDPOINT: Start Analysis for all pending documents
# POST /api/documents/start-analysis
# ─────────────────────────────────────────────────────────────
@router.post(
    "/documents/start-analysis",
    summary="Batch analyze all uploaded documents and index them in ChromaDB",
)
async def start_batch_analysis():
    """
    Run pipeline on all uploaded documents in the library.
    """
    summaries = load_all_documents()
    if not summaries:
        return {
            "success": True,
            "message": "No documents found to analyze.",
            "processed_count": 0,
            "results": [],
        }

    results = []
    for s in summaries:
        doc = load_document(s.id)
        if not doc:
            continue

        try:
            indexed = index_document_in_chroma(
                doc.id,
                doc.original_filename,
                doc.pages,
                file_type=Path(doc.original_filename).suffix.lstrip(".").lower() or "pdf",
                document_type=doc.document_type,
            )
            ana = analyze_technical_document(doc.id)
            comp = evaluate_compliance(doc.id)
            doc_status = "Completed" if indexed > 0 else "Extracted - Indexing Failed"
            update_document_status(doc.id, doc_status)

            results.append({
                "document_id": doc.id,
                "filename": doc.original_filename,
                "status": doc_status,
                "indexed_chunks": indexed,
                "analysis": ana,
                "compliance": comp,
            })
        except Exception as err:
            logger.error(f"Error analyzing document {doc.id}: {err}")
            update_document_status(doc.id, "Extracted - Indexing Failed")
            results.append({
                "document_id": doc.id,
                "filename": doc.original_filename,
                "status": "error",
                "error": str(err),
            })

    return {
        "success": True,
        "processed_count": len(results),
        "results": results,
    }


# ─────────────────────────────────────────────────────────────
# ENDPOINT: Get full analysis & compliance report for a document
# GET /api/documents/{document_id}/analysis-full
# ─────────────────────────────────────────────────────────────
@router.get(
    "/documents/{document_id}/analysis-full",
    summary="Get combined technical analysis and compliance report",
)
async def get_document_full_analysis(document_id: str):
    doc = load_document(document_id)
    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document '{document_id}' not found.",
        )

    analysis_report = analyze_technical_document(document_id)
    compliance_report = evaluate_compliance(document_id)

    return {
        "document_id": document_id,
        "filename": doc.original_filename,
        "status": doc.status,
        "analysis": analysis_report,
        "compliance": compliance_report,
    }


# ─────────────────────────────────────────────────────────────
# ENDPOINT: Index a single document into ChromaDB
# POST /api/documents/{document_id}/index
# ─────────────────────────────────────────────────────────────
@router.post(
    "/documents/{document_id}/index",
    summary="Index an extracted document into ChromaDB vector database",
)
async def index_document(document_id: str):
    """
    Splits document pages into section-aware chunks, generates 384-dim embeddings,
    and stores them into the persistent ChromaDB collection.
    """
    doc = load_document(document_id)
    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document '{document_id}' not found.",
        )

    try:
        indexed_count = index_document_in_chroma(
            doc.id,
            doc.original_filename,
            doc.pages,
            file_type=Path(doc.original_filename).suffix.lstrip(".").lower() or "pdf",
            document_type=doc.document_type,
        )
        if indexed_count == 0:
            update_document_status(doc.id, "Extracted - Indexing Failed")
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Document contains no extractable text chunks to index.",
            )
        update_document_status(doc.id, "Indexed")
        return {
            "success": True,
            "document_id": doc.id,
            "filename": doc.original_filename,
            "status": "Indexed",
            "indexed_chunks": indexed_count,
            "message": f"Successfully indexed {indexed_count} chunks into ChromaDB.",
        }
    except HTTPException:
        raise
    except Exception as exc:
        logger.error(f"Failed to index document {document_id}: {exc}")
        update_document_status(doc.id, "Extracted - Indexing Failed")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Indexing failed: {exc}",
        )


# ─────────────────────────────────────────────────────────────
# ENDPOINT: Get document processing & indexing status
# GET /api/documents/{document_id}/status
# ─────────────────────────────────────────────────────────────
@router.get(
    "/documents/{document_id}/status",
    summary="Get document processing and indexing status",
)
async def get_document_status(document_id: str):
    """
    Returns the current lifecycle status and live ChromaDB chunk count of a document.
    """
    doc = load_document(document_id)
    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document '{document_id}' not found.",
        )

    chunk_count = get_document_chunk_count(doc.id)
    return {
        "document_id": doc.id,
        "filename": doc.original_filename,
        "status": doc.status,
        "is_indexed": chunk_count > 0,
        "indexed_chunks": chunk_count,
        "total_pages": doc.total_pages,
        "total_words": doc.total_words,
        "document_type": doc.document_type,
        "upload_time": doc.upload_time,
    }


