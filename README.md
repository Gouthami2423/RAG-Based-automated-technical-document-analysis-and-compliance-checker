# DOCUMIND — RAG-Based Automated Technical Document Analysis and Compliance Checker

## Project Objective
DOCUMIND is an evidence-based technical document analysis, semantic retrieval, and on-demand compliance verification platform. It enables users to ingest multi-format technical specifications, research papers, and control catalogs, inspect extracted structure and document-aware gaps, run cited retrieval-only Q&A, and evaluate target documents against user-entered requirements or uploaded reference standards.

---

## Current Architecture & Technologies
- **Backend API:** Python, FastAPI, Uvicorn, Pydantic v2 (`backend/main.py`, `backend/routers/`, `backend/services/`)
- **Document Extraction:** PyMuPDF (`pymupdf` / `fitz`), `python-docx`, HTML/plain-text parsers (`backend/services/pdf_service.py`)
- **Embeddings & Vector Store:** ChromaDB persistent vector database (`chroma_db/`) using offline 384-dimensional `ONNXMiniLM_L6_V2` (`all-MiniLM-L6-v2`) embeddings (`backend/services/chroma_service.py`)
- **Frontend SPA:** Vanilla HTML5, CSS3 (5 user-selectable soft light themes persisted in `localStorage`), and modular JavaScript (`frontend/`)
- **Revision Export:** Versioned `.docx` generation (`backend/services/docx_service.py`)

> **Current AI / LLM Status (Retrieval-Only Phase):** No external LLM (Gemini, OpenAI, or cloud API) and no local LLM is currently active. Chatbot answers, analysis outputs, and compliance checks rely strictly on PyMuPDF/DOCX/TXT extraction, MiniLM dense vector embeddings, ChromaDB retrieval, and deterministic heuristics (`backend/services/llm_service.py` retains a disabled `LocalLLMProvider` stub for future offline LLM research and integration).

---

## Key Capabilities Implemented

### 1. Document Ingestion, Page Extraction & Indexing Metrics
- Supports **PDF, DOCX, TXT, and HTML** uploads up to 50 MB.
- Extracts text page-by-page without silent failures, recording actual backend counts:
  - Total pages, successfully extracted pages, failed/empty pages
  - Structural sections detected vs. displayed
  - Semantic text chunks created (~140 words with 20-word overlap)
  - 384-dim embeddings generated and vectors stored in ChromaDB (`uploaded_documents`)
- Clean deletion across `uploads/`, `extracted_data/`, and ChromaDB vectors via the Document Library.

### 2. Document Analysis Workspace (4 Tabs)
The workspace analysis view focuses strictly on four evidence-based tabs (`Summary & Indexing` default):
1. **Summary & Indexing:** Filename, detected document profile, exact page extraction counts, section counts, chunk/embedding/vector totals, and indexing status.
2. **Structure:** Deduplicated section hierarchy separating main headings, subheadings, security control identifiers (e.g., `AC-2: Account Management`, `AC-21`), and inferred groupings while filtering running page labels (`PAGE XX`) and header/footer artifacts. Includes pagination (`20` entries per page) and direct page navigation into the Document Viewer.
3. **Missing Info:** Document-aware profile detection (`Security & Privacy Control Catalog`, `Software Requirements Specification (SRS)`, `Technical Design & Architecture Specification`, `Research Paper`, `Security Policy`, `Technical Document`) that inspects headings, paragraphs, tables, appendices, and semantic chunks using equivalent terminology. Outputs `PRESENT`, `POTENTIALLY MISSING`, `INCONCLUSIVE`, or `NOT APPLICABLE` with confidence and supporting evidence.
4. **Recommendations:** Evidence-linked recommendations derived strictly from flagged gaps, internal findings, or unextracted pages (displaying `"No evidence-based recommendations identified from the current analysis."` when none apply).

### 3. Separate On-Demand Compliance Checker (Two Methods)
Triggered independently via the workspace **Compliance Checker** button (no automatic checks run upon upload):
- **Method A – Enter Requirements (Default):** Select a target document, enter/paste requirements one per line, review/add/edit/remove individual rows (auto-assigning `REQ-01`, `REQ-02`, ... when IDs are omitted), and evaluate against the target document.
- **Method B – Upload Standard:** Keep reference documents strictly separate from target documents; upload/select a reference PDF/DOCX/TXT standard, extract candidate clauses (`POST /api/compliance/extract-requirements`), review/edit/select/deselect clauses before evaluation, and assess selected items against the target document.
- Assigns `COMPLIANT`, `PARTIALLY COMPLIANT`, `NON-COMPLIANT`, `INCONCLUSIVE`, or `NOT APPLICABLE` with confidence level, supporting passage, exact page citation, missing aspects, and corrective action. Includes explicit denominator calculation when showing match rates and discloses extraction/evaluation counts when the 25-requirement run limit is reached.

### 4. Retrieval-Only Chatbot
- Uses MiniLM query embedding and ChromaDB similarity search with strict `doc_id` filtering when a document is selected.
- Distinguishes document Q&A, standard clause queries, detected compliance-issue queries, and technical-gap queries (never returning arbitrary passages as detected compliance issues when no assessment has been run).
- Filters non-substantive citation lists, DOI footers, and withdrawn-control cross-pointers, returning exact `"Insufficient evidence in the uploaded documents."` when relevant evidence is unavailable.

---

## Installation & Running Locally

```powershell
# 1. Activate existing virtual environment
.\venv\Scripts\Activate.ps1

# 2. Install dependencies if setting up fresh
pip install -r requirements.txt

# 3. Start the FastAPI server
.\venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
```

Open `http://127.0.0.1:8000/app` in your browser (interactive API docs at `/docs`).

---

## Current Limitations & Future Phase
- **No generative synthesis:** Answers and assessments display retrieved document evidence and deterministic checks rather than natural-language LLM synthesis.
- **25-requirement run limit:** Individual on-demand compliance runs evaluate up to 25 extracted/selected clauses at a time to maintain predictable latency without an LLM.
- **Decision support only:** Compliance results support technical review and do not constitute official regulatory certification.
- **Planned Next Phase:** Offline / lightweight local LLM research and integration (`LOCAL_LLM_ENABLED = True` via `backend/services/llm_service.py`) grounded in verified ChromaDB retrieval.
