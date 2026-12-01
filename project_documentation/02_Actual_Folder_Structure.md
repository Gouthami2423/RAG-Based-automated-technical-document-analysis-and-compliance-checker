# 02 – DOCUMIND: Actual Folder Structure

> All paths are relative to the project root: `c:\Users\GOUTHAMI\Desktop\RAG project\`

---

## Complete Directory Tree

```
RAG project/
│
├── .env                              ← Environment variables (secrets, config)
├── .gitignore                        ← Git ignore rules (excludes venv, .env)
├── requirements.txt                  ← Python package list (pip install -r)
├── run.bat.txt                       ← Windows startup script (rename to run.bat)
├── sample_research_paper.pdf         ← Sample PDF for quick testing
│
├── backend/                          ← All Python server code
│   ├── __init__.py
│   ├── main.py                       ← FastAPI app entry point
│   ├── config.py                     ← All configuration variables and paths
│   │
│   ├── models/
│   │   ├── __init__.py
│   │   └── schemas.py                ← All Pydantic data models (request/response shapes)
│   │
│   ├── routers/
│   │   ├── __init__.py               ← Exports all 4 routers
│   │   ├── documents.py              ← Upload, list, delete, index, status endpoints
│   │   ├── chats.py                  ← Chat conversations, RAG Q&A endpoints
│   │   ├── analysis.py               ← Analysis and compliance endpoints
│   │   └── dashboard.py              ← /api/health and /api/stats endpoints
│   │
│   ├── services/
│   │   ├── __init__.py
│   │   ├── pdf_service.py            ← Text extraction for PDF/DOCX/TXT/HTML + JSON persistence
│   │   ├── chroma_service.py         ← ChromaDB client, chunking, embedding, indexing, retrieval
│   │   ├── chat_service.py           ← Conversation management, RAG retrieval, answer formatting
│   │   ├── analysis_service.py       ← Technical analysis and compliance evaluation
│   │   ├── docx_service.py           ← Generate revised .docx files
│   │   └── llm_service.py            ← LLM integration stub (Week 4 — not yet implemented)
│   │
│   └── utils/
│       ├── __init__.py
│       └── file_utils.py             ← UUID generation, filename sanitisation, extension validation
│
├── frontend/                         ← All browser-side code (HTML, CSS, JS)
│   ├── index.html                    ← Single HTML page (the entire app lives here)
│   ├── css/
│   │   └── styles.css               ← DOCUMIND navy blue theme and all component styles
│   └── js/
│       ├── api.js                    ← All fetch() calls to backend API (single source of truth)
│       ├── app.js                    ← SPA page router + shared utilities (showToast, formatDate)
│       ├── dashboard.js              ← Main workspace: upload, analysis panel, right chatbot
│       ├── library.js               ← Document Library page (table/grid, search, delete)
│       ├── viewer.js                 ← Document Reader (page-by-page text, analysis, compliance)
│       ├── chat.js                   ← Chat history sidebar and full chat page
│       └── documents.js             ← (Legacy) earlier document page helper
│
├── uploads/                          ← Uploaded original files (never served to public)
│   └── {uuid}_{safe_filename}.pdf   ← Example: 7b667107-..._Attention_is_all_you_need.pdf
│
├── extracted_data/                   ← Extracted text as JSON (the "flat file database")
│   ├── {uuid}.json                   ← Full document with all pages and metadata
│   ├── {uuid}_analysis.json          ← Cached technical analysis report
│   └── {uuid}_compliance.json        ← Cached compliance evaluation report
│
├── chats_data/                       ← Conversation history files
│   └── {conversation_uuid}.json
│
├── chroma_db/                        ← ChromaDB persistent vector storage (binary)
│   └── (ChromaDB internal files)
│
├── reference_documents/              ← Categorised copies of uploaded files
│   ├── research_papers/
│   │   └── {uuid}_filename.pdf
│   └── technical_documents/
│       ├── documind_architecture.docx
│       ├── iso_compliance_standard.html
│       └── network_security_protocol.txt
│
├── revisions/                        ← Generated DOCX revision files
│   └── Revised_{short_id}_v{n}.docx
│
└── venv/                             ← Python virtual environment (do not edit)
```

---

## File-by-File Explanation

### Root Level

| File | Purpose |
|---|---|
| `.env` | Stores `APP_NAME`, `APP_VERSION`, `MAX_FILE_SIZE_MB`. Loaded by `python-dotenv`. Never commit to Git |
| `requirements.txt` | Lists all Python packages. Run `pip install -r requirements.txt` to install them all |
| `run.bat.txt` | Windows convenience script. Rename to `run.bat` to use it as a double-click launcher |
| `sample_research_paper.pdf` | Test PDF for quick demonstrations |

---

### backend/main.py

**Purpose:** Creates the FastAPI application instance and wires everything together.

**What it does:**
- Creates `app = FastAPI(...)` with title, version, and lifespan
- Adds `CORSMiddleware` to allow browser requests from `localhost:5500` and `localhost:8000`
- Mounts `frontend/` directory at `/app` (serves HTML/CSS/JS statically)
- Includes all 4 routers under the `/api` prefix
- Redirects `/` → `/app/index.html`
- Logs startup information (paths, Swagger URL, frontend URL)

**Called by:** Uvicorn (`uvicorn backend.main:app --reload`)
**Calls:** All routers, `config.py`

---

### backend/config.py

**Purpose:** Single place for all configuration values and directory paths.

**Key variables:**
```python
BASE_DIR           = Path(__file__).parent.parent  # → RAG project/
UPLOAD_DIR         = BASE_DIR / "uploads"
EXTRACTED_DATA_DIR = BASE_DIR / "extracted_data"
CHATS_DATA_DIR     = BASE_DIR / "chats_data"
CHROMA_DB_DIR      = BASE_DIR / "chroma_db"
FRONTEND_DIR       = BASE_DIR / "frontend"
REVISIONS_DIR      = BASE_DIR / "revisions"
REFERENCE_DOCS_DIR = BASE_DIR / "reference_documents"

APP_NAME           = "DocuMind — Technical Document Intelligence"
APP_VERSION        = "1.1.0"
MAX_FILE_SIZE_MB   = 50
MAX_FILE_SIZE_BYTES = 50 * 1024 * 1024
ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt", ".html", ".htm"}
GEMINI_API_KEY     = ""  # Empty — LLM not yet integrated
```

**Called by:** Every service and router that needs a path.

---

### backend/models/schemas.py

**Purpose:** Defines the shapes (data contracts) of all request bodies and API responses using Pydantic.

**Key classes:**

| Class | Fields | Purpose |
|---|---|---|
| `PageContent` | page_number, text, char_count, word_count, has_text | One page of extracted text |
| `DocumentSummary` | id, original_filename, file_size_bytes, total_pages, total_words, upload_time, document_type, status | Lightweight doc info (for list views) |
| `DocumentDetail` | extends Summary + pages (list of PageContent) | Full document with all text |
| `UploadResponse` | document_id, message, filename, total_pages, etc. | Returned after upload |
| `AnalysisFinding` | id, category, title, description, page_number, severity, suggested_revision | One analysis finding |
| `DocumentAnalysisReport` | document_id, findings, executive_summary, missing_sections | Full analysis report |
| `ComplianceItem` | id, requirement_name, status, evidence_text, page_number | One compliance check |
| `ComplianceReport` | document_id, compliance_score_percent, items | Full compliance report |
| `RetrievedEvidence` | text, page_number, section_name, similarity_score, doc_id, filename | One retrieved passage |
| `ChatMessage` | role, content, timestamp | One chat message (user/assistant) |
| `RevisionVersionInfo` | revision_id, revision_number, docx_filename, download_url | DOCX revision metadata |

---

### backend/routers/__init__.py

```python
from backend.routers.documents import router as documents_router
from backend.routers.dashboard  import router as dashboard_router
from backend.routers.chats      import router as chats_router
from backend.routers.analysis   import router as analysis_router
```
Exports all 4 routers so `main.py` can import them in one line.

---

### backend/services/pdf_service.py

**Purpose:** Text extraction engine and JSON document store. Handles all 4 file formats.

**Key functions:**
| Function | Input | Output | Called by |
|---|---|---|---|
| `_extract_pdf_pages()` | file_path, filename | `list[PageContent]` | `extract_document_text()` |
| `_extract_docx_pages()` | file_path, filename | `list[PageContent]` | `extract_document_text()` |
| `_extract_txt_pages()` | file_path, filename | `list[PageContent]` | `extract_document_text()` |
| `_extract_html_pages()` | file_path, filename | `list[PageContent]` | `extract_document_text()` |
| `extract_document_text()` | file_path, doc_id, filename, ... | `DocumentDetail` (saved as JSON) | `documents.py` router |
| `load_document()` | doc_id | `DocumentDetail` or `None` | analysis_service, chat_service |
| `load_all_documents()` | — | `list[DocumentSummary]` | documents router (GET /api/documents) |
| `delete_document()` | doc_id | `True/False` | documents router (DELETE /api/documents/{id}) |
| `compute_stats()` | — | dict with counts | dashboard router |
| `update_document_status()` | doc_id, new_status | bool | documents router |

---

### backend/services/chroma_service.py

**Purpose:** Everything related to vector embeddings and semantic search.

**Key functions:**
| Function | Purpose |
|---|---|
| `get_embedding_function()` | Loads ONNXMiniLM_L6_V2 (384-dim, offline) |
| `get_chroma_client()` | Creates/reuses PersistentClient at `chroma_db/` |
| `get_uploaded_collection()` | Gets/creates `uploaded_documents` collection |
| `get_reference_collection()` | Gets/creates `trusted_reference_materials` collection |
| `detect_heading()` | Checks if a text line matches a known section heading pattern |
| `chunk_document_pages()` | Splits pages into semantic chunks with overlap |
| `index_document_in_chroma()` | Embeds and stores all chunks of one document |
| `delete_from_chroma()` | Removes all chunks for a given doc_id |
| `query_chroma()` | Embeds user query and returns top-k similar passages |

---

### backend/services/chat_service.py

**Purpose:** Manages conversation history and formats RAG responses.

**Key functions:**
| Function | Purpose |
|---|---|
| `create_conversation()` | Creates a new chat session JSON file |
| `add_message_to_conversation()` | Appends a message to conversation history |
| `retrieve_evidence()` | Calls `query_chroma()` and formats citations |
| `get_all_conversations()` | Returns list of all chat sessions |
| `load_conversation()` | Returns full history for one conversation |
| `delete_conversation()` | Removes conversation file |

---

### backend/services/analysis_service.py

**Purpose:** Keyword-based document analysis and compliance checking.

**Key functions:**
| Function | Purpose |
|---|---|
| `analyze_technical_document()` | Checks for missing sections, unsupported superlatives, ambiguous terms |
| `evaluate_compliance()` | Checks document against 5 ISO/IEEE requirements using keyword matching |
| `apply_revisions_and_generate_docx()` | Creates revised DOCX incorporating accepted findings |

---

### backend/utils/file_utils.py

**Purpose:** Small helper functions for file operations.

**Functions:**
| Function | Purpose |
|---|---|
| `generate_document_id()` | Returns a new UUID (e.g., `7b667107-9c51-4b96-83ce-b51f5eb484bc`) |
| `get_stored_filename()` | Creates safe filename: `{uuid}_{sanitised_name}` |
| `is_valid_extension()` | Checks if file extension is in allowed set |
| `is_valid_pdf()` | Checks PDF magic bytes (%PDF) |

---

### frontend/index.html

**Purpose:** The single HTML page. All "pages" (dashboard, library, viewer, settings) live as hidden `<div>` elements inside this one file. JavaScript shows/hides them.

**Key elements:**
- `<div id="page-dashboard">` — Main workspace
- `<div id="page-document-library">` — Library page container
- `<div id="page-viewer">` — Document reader container
- `<div id="page-settings">` — Settings container
- `<div id="delete-doc-modal">` — Confirmation modal for deletion
- `<div id="toast-container">` — Toast notifications

**Scripts loaded (in order):**
1. `api.js` — Must load first (all others call it)
2. `app.js` — Router and utilities
3. `dashboard.js`
4. `library.js`
5. `viewer.js`
6. `chat.js`
7. `documents.js`

---

### frontend/js/api.js

**Purpose:** Central API communication layer. Every HTTP call to the backend goes through here.

**Key functions** (all use `fetch()` to call backend):
| JS Function | Backend Endpoint |
|---|---|
| `api.health()` | `GET /api/health` |
| `api.getStats()` | `GET /api/stats` |
| `api.uploadDocument(formData)` | `POST /api/documents/upload` |
| `api.getDocuments()` | `GET /api/documents` |
| `api.getDocument(id)` | `GET /api/documents/{id}` |
| `api.deleteDocument(id)` | `DELETE /api/documents/{id}` |
| `api.indexDocument(id)` | `POST /api/documents/{id}/index` |
| `api.getDocumentStatus(id)` | `GET /api/documents/{id}/status` |
| `api.getConversations()` | `GET /api/chats` |
| `api.createConversation(data)` | `POST /api/chats` |
| `api.sendMessage(convId, msg)` | `POST /api/chats/{id}/messages` |
| `api.quickAsk(question, docId)` | `POST /api/chats/quick-ask` |
| `api.getAnalysis(id)` | `GET /api/documents/{id}/analysis` |
| `api.getCompliance(id)` | `GET /api/documents/{id}/compliance` |

---

### Storage Directories

| Directory | Contains | Managed by |
|---|---|---|
| `uploads/` | Original uploaded files. Names: `{uuid}_{safe_name}.pdf` | `pdf_service.py` / `documents.py` |
| `extracted_data/` | JSON files with extracted text. Names: `{uuid}.json` | `pdf_service.py` |
| `chroma_db/` | ChromaDB binary files (embeddings + index) | `chroma_service.py` |
| `chats_data/` | JSON files, one per conversation | `chat_service.py` |
| `revisions/` | Generated DOCX files for accepted revisions | `analysis_service.py` / `docx_service.py` |
| `reference_documents/` | Categorised copies of uploaded files | `documents.py` router |
