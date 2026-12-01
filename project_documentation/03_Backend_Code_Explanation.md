# 03 – DOCUMIND: Backend Code Explanation (Beginner-Friendly)

---

## A. main.py — The Application Entry Point

### What is main.py?

Think of `main.py` as the **reception desk** of the application. It does not do any heavy work itself, but it:
- Opens the building (starts the server)
- Registers all the departments (routers)
- Tells the server where the front door is (static frontend)
- Handles the lobby (CORS, root redirect)

### How the FastAPI Application Is Created

```python
# backend/main.py (line 159)
app = FastAPI(
    title="DocuMind — Technical Document Intelligence API",
    description="A PDF Research & Document Management Platform.",
    version=APP_VERSION,     # from config.py → "1.1.0"
    docs_url="/docs",        # Swagger UI URL
    redoc_url="/redoc",      # ReDoc URL
    lifespan=lifespan,       # startup/shutdown handler
)
```

**What each line means:**
- `FastAPI(...)` — Creates the web application object
- `title` — Label shown in Swagger at `/docs`
- `docs_url="/docs"` — Makes the interactive API explorer available at that URL
- `lifespan=lifespan` — Runs startup code (logging paths) before serving requests

### How CORS Is Configured

```python
# backend/main.py (line 181)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5500", "http://127.0.0.1:5500",
                   "http://localhost:8000", "http://127.0.0.1:8000"],
    allow_credentials=True,
    allow_methods=["*"],    # GET, POST, DELETE, PUT, OPTIONS, etc.
    allow_headers=["*"],
)
```

**Why this is needed:** Browsers block JavaScript from calling APIs on a different "origin" (port). The frontend at port 8000 must be explicitly allowed to call the API also at port 8000.

### How the Frontend Is Served

```python
# backend/main.py (line 208)
app.mount(
    "/app",
    StaticFiles(directory=str(FRONTEND_DIR), html=True),
    name="frontend",
)
```

This tells FastAPI: "Serve every file inside `frontend/` at the URL path `/app/...`"

Result:
- `frontend/index.html` → `http://127.0.0.1:8000/app/index.html`
- `frontend/css/styles.css` → `http://127.0.0.1:8000/app/css/styles.css`

### How Routers Are Registered

```python
# backend/main.py (lines 244-247)
app.include_router(documents_router, prefix="/api")
app.include_router(dashboard_router, prefix="/api")
app.include_router(chats_router,     prefix="/api")
app.include_router(analysis_router,  prefix="/api")
```

Each router defines its own sub-prefix internally. For example, `documents_router` defines `/documents/upload`, so the full path becomes `/api/documents/upload`.

### How the Server Starts

```
# In Windows terminal (from project root):
venv\Scripts\activate
uvicorn backend.main:app --reload --port 8000
```

- `uvicorn` — The ASGI server (like a waiter who listens for HTTP requests)
- `backend.main:app` — Tells uvicorn where the FastAPI object is (file: `backend/main.py`, variable: `app`)
- `--reload` — Automatically restarts when you save a Python file (development only)
- `--port 8000` — Listen on port 8000

---

## B. config.py — Configuration and Paths

```python
# backend/config.py
BASE_DIR = Path(__file__).parent.parent
# __file__ is config.py → parent is backend/ → parent.parent is RAG project/
# So BASE_DIR = c:\Users\GOUTHAMI\Desktop\RAG project\

UPLOAD_DIR         = BASE_DIR / "uploads"           # Where raw files are saved
EXTRACTED_DATA_DIR = BASE_DIR / "extracted_data"    # Where JSON text data is saved
CHROMA_DB_DIR      = BASE_DIR / "chroma_db"         # Where vector index lives
FRONTEND_DIR       = BASE_DIR / "frontend"           # Served as static files
CHATS_DATA_DIR     = BASE_DIR / "chats_data"        # Conversation files
REVISIONS_DIR      = BASE_DIR / "revisions"         # Generated DOCX files

# These directories are created on startup if they don't exist:
for _dir in [UPLOAD_DIR, EXTRACTED_DATA_DIR, CHATS_DATA_DIR, ...]:
    _dir.mkdir(parents=True, exist_ok=True)

APP_NAME         = os.getenv("APP_NAME", "DocuMind")  # From .env file
APP_VERSION      = os.getenv("APP_VERSION", "1.1.0")
MAX_FILE_SIZE_MB = int(os.getenv("MAX_FILE_SIZE_MB", "50"))
MAX_FILE_SIZE_BYTES = MAX_FILE_SIZE_MB * 1024 * 1024  # 52,428,800 bytes

ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt", ".html", ".htm"}
GEMINI_API_KEY     = os.getenv("GEMINI_API_KEY", "")   # Empty — LLM not yet set up
```

**Key point:** Every service imports what it needs from `config.py`. If you ever change a path, you change it in one place and every file benefits automatically.

---

## C. routers/ — Request Handlers

### What Is a Router?

A router is like a **department** in a company. The receptionist (main.py) knows which department handles which request. The router receives the request, calls the right worker (service), and sends back the result.

A router does NOT do the actual work. It only:
1. Receives the HTTP request
2. Validates the input (using Pydantic)
3. Calls a service function
4. Returns the result as an HTTP response

---

### routers/documents.py

**Responsibility:** Everything related to documents — upload, list, view, delete, index.

#### Upload Endpoint (most important)

```python
# backend/routers/documents.py (line 87)
@router.post("/documents/upload", response_model=UploadResponse, status_code=201)
async def upload_document(
    file: UploadFile = File(...),
    document_type: str = Form(default="research_paper"),
):
```

**Step-by-step logic:**
1. Check file extension is in `ALLOWED_EXTENSIONS` → else 400 error
2. Read file bytes, check size ≤ 50 MB → else 413 error
3. If PDF, verify magic bytes (%PDF) → else 422 error
4. Generate UUID: `doc_id = generate_document_id()`
5. Save file: `uploads/{doc_id}_{safe_name}.ext`
6. Copy to: `reference_documents/research_papers/{doc_id}_{safe_name}.ext`
7. Call: `extract_document_text(file_path, doc_id, filename, ...)` → creates `extracted_data/{doc_id}.json`
8. Return `UploadResponse` with doc_id, pages, words, etc.

#### Other Endpoints in documents.py

```python
GET  /documents                     → load_all_documents()
GET  /documents/{id}                → load_document(id)
DELETE /documents/{id}              → delete_document(id) + delete_from_chroma(id)
POST /documents/{id}/index          → index_document_in_chroma(id, ...)
GET  /documents/{id}/status         → returns status badge (Uploaded/Extracted/Indexed)
GET  /documents/{id}/analysis       → analyze_technical_document(id) or load cached
GET  /documents/{id}/compliance     → evaluate_compliance(id) or load cached
GET  /documents/{id}/analysis-full  → combined analysis + compliance
POST /documents/start-analysis      → batch: analyse + compliance for selected doc IDs
```

---

### routers/chats.py

**Responsibility:** Conversation management and RAG-based Q&A.

```python
GET  /chats              → list all conversation files
POST /chats              → create new conversation (returns conversation_id)
GET  /chats/{id}         → load full conversation history
POST /chats/{id}/messages → add message; if user message, run RAG retrieval
PUT  /chats/{id}/rename  → rename a conversation
DELETE /chats/{id}       → delete conversation file
POST /chats/quick-ask    → ask a question (no conversation state required)
POST /chats/retrieve     → low-level retrieval test (returns raw passages)
POST /retrieval/test     → alternate retrieval test endpoint
```

**The most important — `POST /chats/{id}/messages`:**
1. Saves the user's message to conversation
2. Calls `retrieve_evidence(question, doc_id)` → queries ChromaDB
3. If passages found (score ≥ 0.20), formats them with page citations
4. If no passages found, returns: "Insufficient evidence in the indexed document"
5. Saves assistant reply to conversation
6. Returns the reply

---

### routers/dashboard.py

```python
GET /health → {"status": "ok", "app": "DOCUMIND", "version": "1.1.0"}
GET /stats  → {"total_documents": 1, "research_papers": 1, ...}
```

---

### routers/analysis.py

```python
POST /analysis/{id}/accept-finding    → Mark a finding as accepted
POST /analysis/{id}/reject-finding    → Mark a finding as rejected
POST /analysis/{id}/generate-revision → Create revised DOCX with accepted findings
GET  /revisions/{filename}            → Download generated DOCX
```

---

## D. services/ — Business Logic

### pdf_service.py — Text Extraction

#### PDF Extraction (PyMuPDF)

```python
# backend/services/pdf_service.py (line 96)
def _extract_pdf_pages(file_path, original_filename):
    doc = pymupdf.open(str(file_path))   # Opens the PDF
    pages_data = []
    for idx in range(len(doc)):          # Loop over every page
        page_number = idx + 1
        page = doc[idx]
        raw_text = page.get_text("text") # Extract all text from this page
        text = raw_text.strip()
        char_count = len(text)
        word_count = len(text.split()) if text else 0
        has_text = char_count >= 20      # Flag image-only pages
        
        pages_data.append(PageContent(
            page_number=page_number,
            text=text if has_text else "[Page X — image-only]",
            char_count=char_count,
            word_count=word_count,
            has_text=has_text,
        ))
    doc.close()
    return pages_data
```

**What this does:** Opens the PDF, iterates over every page, extracts all readable text, counts characters and words, flags image-only pages (no OCR yet), and returns a structured list.

#### DOCX Extraction (python-docx)

```python
def _extract_docx_pages(file_path, original_filename):
    doc = docx.Document(str(file_path))  # Opens Word document
    blocks = []
    for p in doc.paragraphs:            # Read each paragraph
        if p.text.strip():
            blocks.append(p.text.strip())
    for table in doc.tables:            # Read tables
        for row in table.rows:
            row_vals = [c.text.strip() for c in row.cells if c.text.strip()]
            if row_vals:
                blocks.append(" | ".join(row_vals))
    return _paginate_text_blocks(blocks, words_per_page=350)
```

Since DOCX has no "pages", the helper `_paginate_text_blocks()` groups paragraphs into 350-word virtual pages.

#### HTML Extraction (BeautifulSoup)

```python
def _extract_html_pages(file_path, original_filename):
    soup = BeautifulSoup(raw_html, "html.parser")
    for element in soup(["script", "style", "noscript", "svg"]):
        element.decompose()              # Remove non-content tags
    blocks = []
    for tag in soup.find_all(["h1","h2","h3","p","li","td"]):
        t = tag.get_text().strip()
        if t and len(t) > 3:
            blocks.append(t)
    return _paginate_text_blocks(blocks, words_per_page=350)
```

---

### chroma_service.py — Embeddings and Vector Search

#### The Embedding Function

```python
# backend/services/chroma_service.py (line 48)
def get_embedding_function():
    global _embedding_fn
    if _embedding_fn is None:
        _embedding_fn = embedding_functions.ONNXMiniLM_L6_V2()
        # This is the all-MiniLM-L6-v2 model running locally via ONNX
        # It converts text → 384-dimensional number vector
        # Runs completely offline (no API key needed)
    return _embedding_fn
```

**What is an embedding?** A list of 384 numbers (floats) that represents the *meaning* of a text. Similar texts get similar number lists. Example:
- "What is attention?" → [0.12, -0.34, 0.56, ...] (384 numbers)
- "Define self-attention" → [0.11, -0.33, 0.57, ...] (similar numbers, because similar meaning)

#### Section-Aware Chunking

```python
# backend/services/chroma_service.py (line 107)
HEADING_PATTERNS = [
    (r"^(?:abstract)\b", "Abstract", "abstract"),
    (r"^introduction\b", "1 Introduction", "introduction"),
    (r"^multi-head attention\b", "3.2.2 Multi-Head Attention", "body"),
    # ... 25+ patterns for research paper sections
]

def detect_heading(line: str):
    """Check if a line is a known section heading."""
    for pattern, label, sec_type in HEADING_PATTERNS:
        if re.match(pattern, line.strip().lower()):
            return label, sec_type
    return None, None
```

#### chunk_document_pages() — The Chunking Algorithm

```python
# backend/services/chroma_service.py
def chunk_document_pages(doc_id, filename, pages, target_chunk_words=140, overlap_words=20):
    chunks = []
    current_chunk_words = []
    current_section = "Introduction"
    current_section_type = "body"   # Default; avoids metadata-only content being filtered
    
    for page in pages:
        lines = page.text.split("\n")
        for line in lines:
            heading, sec_type = detect_heading(line)
            if heading:                          # New section detected
                if current_chunk_words:          # Save current chunk first
                    save_chunk(...)
                    current_chunk_words = []
                current_section = heading        # Update section name
                current_section_type = sec_type
            else:
                current_chunk_words += line.split()
                if len(current_chunk_words) >= target_chunk_words:
                    save_chunk(...)
                    # Keep last overlap_words for context continuity
                    current_chunk_words = current_chunk_words[-overlap_words:]
    return chunks
```

**What this does:**
- Reads every line of every page
- When a heading (like "3.2 Attention") is detected, starts a new chunk
- When a chunk reaches ~140 words, saves it and starts a new one
- Keeps 20 words of overlap so context is not cut abruptly

**Why overlap?** If a sentence spans a chunk boundary, neither chunk would fully contain it. The overlap ensures at least one chunk has the complete sentence.

#### index_document_in_chroma() — Storing in ChromaDB

```python
def index_document_in_chroma(doc_id, filename, pages):
    collection = get_uploaded_collection()
    
    # 1. Remove any existing chunks for this document (prevents duplicates)
    collection.delete(where={"doc_id": doc_id})
    
    # 2. Create chunks
    chunks = chunk_document_pages(doc_id, filename, pages)
    
    # 3. Prepare data for ChromaDB
    ids = [c["id"] for c in chunks]            # Unique ID for each chunk
    texts = [c["text"] for c in chunks]         # Actual text
    metadatas = [c["metadata"] for c in chunks] # Page number, section, doc_id
    
    # 4. Store (ChromaDB auto-generates embeddings using our function)
    collection.add(ids=ids, documents=texts, metadatas=metadatas)
```

**Metadata stored per chunk:**
```python
{
    "doc_id": "7b667107-9c51-4b96-83ce-b51f5eb484bc",
    "filename": "Attention is all you need.pdf",
    "page_number": 5,
    "section_name": "3.2.2 Multi-Head Attention",
    "section_type": "body",
    "chunk_index": 23,
    "word_count": 138
}
```

#### query_chroma() — Retrieval

```python
def query_chroma(query_text, doc_id=None, n_results=5, min_score=0.20):
    collection = get_uploaded_collection()
    
    where_filter = {}
    if doc_id:
        where_filter["doc_id"] = doc_id  # Only search this document
    
    results = collection.query(
        query_texts=[query_text],  # ChromaDB embeds this automatically
        n_results=n_results,
        where=where_filter if where_filter else None,
    )
    
    # results["distances"] → list of cosine distances (0=identical, 2=opposite)
    # Convert to similarity: score = 1 - distance
    passages = []
    for i, text in enumerate(results["documents"][0]):
        distance = results["distances"][0][i]
        score = 1.0 - distance           # Convert distance to similarity
        if score >= min_score:           # Threshold filter
            passages.append(RetrievedEvidence(
                text=text,
                page_number=results["metadatas"][0][i]["page_number"],
                section_name=results["metadatas"][0][i]["section_name"],
                similarity_score=round(score, 4),
                doc_id=doc_id,
                filename=results["metadatas"][0][i]["filename"],
            ))
    return passages
```

---

### analysis_service.py — Technical Analysis

#### analyze_technical_document()

The function performs three checks:

**Check 1 — Section Presence (keyword matching):**
```python
expected_sections = [
    ("Abstract / Overview", ["abstract", "overview"]),
    ("Methodology & Implementation", ["method", "architecture"]),
    ("Evaluation / Metrics", ["result", "evaluation", "benchmark"]),
    ("Limitations & Constraints", ["limitation", "constraint", "future work"]),
]
# If none of the keywords for a section are found in full_text → flag as missing
```

**Check 2 — Unsupported Claims:**
```python
superlatives = ["superior in quality", "state of the art", "perfect accuracy",
                "optimal performance", "infinitely scalable"]
# If a line contains one of these without a table/figure/citation → flagged
```

**Check 3 — Ambiguous Terminology:**
```python
ambiguities = ["very fast", "significantly less time", "relatively small",
               "almost always", "virtually zero"]
# If a line contains one of these → flagged as vague
```

#### evaluate_compliance()

Checks 5 requirements (DEFAULT_COMPLIANCE_STANDARDS):
| ID | Requirement | Keywords Checked |
|---|---|---|
| REQ-01 | System Architecture | architecture, module, component, interface |
| REQ-02 | Mathematical Formulation | formula, equation, parameter, algorithm |
| REQ-03 | Empirical Verification | experiment, benchmark, accuracy, result |
| REQ-04 | Resource Constraints | latency, memory, throughput, gpu, efficiency |
| REQ-05 | Security & Failure Handling | security, error, exception, failure, privacy |

Result: Compliant / Potentially Non-Compliant / Missing Information / Needs Manual Review

---

## E. models/ — Data Shapes

### Why Pydantic?

Pydantic validates that every piece of data has the right type. If a frontend sends `page_number: "five"` instead of `page_number: 5`, Pydantic catches it before the code runs.

```python
# Example from schemas.py
class PageContent(BaseModel):
    page_number: int      # Must be a whole number
    text: str             # Must be a string
    char_count: int
    word_count: int
    has_text: bool        # Must be True or False
```

If you try to create `PageContent(page_number="abc", ...)`, Pydantic raises a validation error immediately.

---

## F. utils/file_utils.py — Helper Functions

```python
import uuid

def generate_document_id() -> str:
    return str(uuid.uuid4())
    # Returns: "7b667107-9c51-4b96-83ce-b51f5eb484bc"
    # uuid4 = random 128-bit number, formatted as 5 hex groups

def get_stored_filename(doc_id: str, original_filename: str) -> str:
    safe = re.sub(r'[^\w\-_.]', '_', original_filename)  # Remove special chars
    return f"{doc_id}_{safe}"
    # Result: "7b667107-..._Attention_is_all_you_need.pdf"

def is_valid_extension(filename: str, allowed: set) -> bool:
    ext = Path(filename).suffix.lower()
    return ext in allowed
    # Path("file.PDF").suffix.lower() → ".pdf"

def is_valid_pdf(content: bytes) -> bool:
    return content[:4] == b"%PDF"
    # First 4 bytes of every valid PDF file = %PDF
    # Prevents uploading a renamed .exe or .zip as a .pdf
```
