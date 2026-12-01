"""
=============================================================
  PYDANTIC SCHEMAS  —  backend/models/schemas.py
=============================================================

📚 WHAT IS PYDANTIC?
   Pydantic is a Python data-validation library. You declare
   a class with type annotations and Pydantic:
     • Validates that incoming data has the correct types
     • Converts compatible types automatically (e.g. "5" → 5)
     • Raises clear error messages when data is wrong
     • Serializes objects to JSON automatically

📚 WHAT IS A SCHEMA?
   A schema defines the SHAPE of data: which fields exist,
   what type each field is, which are required vs optional.
   In an API context:
     • Request schema  → what the client must send
     • Response schema → what the server will return
   FastAPI uses Pydantic schemas to auto-validate AND
   auto-generate Swagger documentation.

📚 SYNTAX QUICK-REFERENCE (Python 3.10+):
     field: str              → required, must be string
     field: str = "default"  → optional with default value
     field: str | None       → can be string or None
     field: str | None = None→ optional, defaults to None
     list[str]               → list of strings (no typing import)

📚 VIVA QUESTION: "What does response_model do in FastAPI?"
   When you set response_model=SomeSchema on an endpoint,
   FastAPI will:
     1. Validate the returned data against the schema
     2. Strip any extra fields not in the schema
     3. Use the schema to generate Swagger documentation
   This prevents accidentally leaking internal data!
=============================================================
"""

from pydantic import BaseModel, Field


# ─────────────────────────────────────────────────────────────
# CORE DATA UNIT: One extracted page
# ─────────────────────────────────────────────────────────────
class PageContent(BaseModel):
    """Extracted content from a single PDF page."""
    page_number: int   = Field(..., ge=1, description="1-indexed page number")
    text: str          = Field(...,       description="Full extracted text from this page")
    char_count: int    = Field(...,       description="Number of characters on this page")
    word_count: int    = Field(...,       description="Approximate word count")
    has_text: bool     = Field(...,       description="False if page appears to be image-only")


# ─────────────────────────────────────────────────────────────
# DOCUMENT SUMMARY: Lightweight metadata, no page text
# Used in list views to avoid sending megabytes of data
# ─────────────────────────────────────────────────────────────
class DocumentSummary(BaseModel):
    """Lightweight document metadata — used for list views."""
    id: str
    original_filename: str
    file_size_bytes: int
    total_pages: int
    total_words: int
    upload_time: str    = Field(..., description="ISO 8601 timestamp")
    document_type: str  = Field(..., description="'research_paper' or 'technical_document'")
    status: str         = Field("Uploaded - Pending Analysis", description="'Uploaded - Pending Analysis', 'Completed', or 'processed'")


# ─────────────────────────────────────────────────────────────
# DOCUMENT DETAIL: Full document with page content
# Used when viewing a specific document
# ─────────────────────────────────────────────────────────────
class DocumentDetail(BaseModel):
    """Full document info including extracted text for every page."""
    id: str
    original_filename: str
    file_size_bytes: int
    total_pages: int
    total_chars: int
    total_words: int
    upload_time: str
    document_type: str
    status: str
    pages: list[PageContent]


# ─────────────────────────────────────────────────────────────
# API RESPONSES
# ─────────────────────────────────────────────────────────────
class UploadResponse(BaseModel):
    """Response returned after a document upload attempt."""
    success: bool
    message: str
    document: DocumentSummary | None = None


class HealthResponse(BaseModel):
    """Server health check response."""
    status: str           = Field(..., description="'healthy' or 'degraded'")
    app_name: str
    version: str
    timestamp: str        = Field(..., description="Current server time (ISO 8601 UTC)")
    total_documents: int


class StatsResponse(BaseModel):
    """Aggregate statistics for the dashboard."""
    total_documents: int
    research_papers: int
    technical_documents: int
    processed_documents: int
    total_pages_extracted: int
    total_words_extracted: int



# ─────────────────────────────────────────────────────────────
# CHAT SCHEMAS
# ─────────────────────────────────────────────────────────────
class RetrievedEvidence(BaseModel):
    """A passage extracted as evidence from a document."""
    document_id: str
    document_title: str
    page_number: int
    section_heading: str = "Body Text"
    section_type: str = "body"
    chunk_id: str = ""
    text_snippet: str
    score: float = Field(..., description="Relevance / similarity score")


class ChatMessage(BaseModel):
    """A message in a conversation."""
    id: str
    role: str = Field(..., description="'user' or 'assistant'")
    content: str
    timestamp: str
    evidence: list[RetrievedEvidence] = []
    document_id: str | None = None
    document_title: str | None = None


class ConversationSummary(BaseModel):
    """Metadata summary of a conversation for sidebar listing."""
    id: str
    title: str
    created_at: str
    updated_at: str
    document_id: str | None = None
    document_title: str | None = None
    message_count: int


class ConversationDetail(BaseModel):
    """Full conversation detail with all messages."""
    id: str
    title: str
    created_at: str
    updated_at: str
    document_id: str | None = None
    document_title: str | None = None
    messages: list[ChatMessage]


class CreateConversationRequest(BaseModel):
    title: str | None = None
    document_id: str | None = None


class RenameConversationRequest(BaseModel):
    title: str


class SendMessageRequest(BaseModel):
    content: str
    document_id: str | None = None


class QueryEvidenceRequest(BaseModel):
    query: str
    document_id: str | None = None
    max_results: int = 4



# ─────────────────────────────────────────────────────────────
# DOCUMENT ANALYSIS & COMPLIANCE SCHEMAS
# ─────────────────────────────────────────────────────────────
class AnalysisFinding(BaseModel):
    id: str
    category: str = Field(..., description="'inconsistency' | 'unsupported_claim' | 'missing_info' | 'technical_highlight'")
    title: str
    description: str
    page_number: int
    quoted_text: str | None = None
    severity: str = Field("medium", description="'high' | 'medium' | 'low'")
    explanation: str
    suggested_revision: str
    accepted: bool = False


class DocumentAnalysisReport(BaseModel):
    document_id: str
    document_title: str
    total_pages: int
    analyzed_at: str
    findings: list[AnalysisFinding]
    executive_summary: str
    missing_sections: list[str]
    unsupported_claims: list[str]
    inconsistencies: list[str]


class ComplianceItem(BaseModel):
    id: str
    requirement_name: str
    requirement_description: str
    status: str = Field(..., description="'Compliant' | 'Potentially Non-Compliant' | 'Missing Information' | 'Needs Manual Review'")
    evidence_text: str | None = None
    page_number: int | None = None
    explanation: str
    recommendation: str
    suggested_revision: str | None = None
    accepted: bool = False


class ComplianceReport(BaseModel):
    document_id: str
    document_title: str
    standard_name: str
    evaluated_at: str
    compliance_score_percent: int
    compliant_count: int
    non_compliant_count: int
    missing_count: int
    manual_review_count: int
    items: list[ComplianceItem]
    summary: str


# ─────────────────────────────────────────────────────────────
# DOCUMENT REVISION & DOCX SCHEMAS
# ─────────────────────────────────────────────────────────────
class RevisionAction(BaseModel):
    finding_id: str
    accepted: bool
    custom_text: str | None = None


class ApplyRevisionsRequest(BaseModel):
    document_id: str
    actions: list[RevisionAction]
    manual_edits: str | None = None


class RevisionVersionInfo(BaseModel):
    revision_id: str
    document_id: str
    original_filename: str
    revision_number: int
    created_at: str
    docx_filename: str
    applied_changes_count: int
    diff_summary: list[dict]
    download_url: str
