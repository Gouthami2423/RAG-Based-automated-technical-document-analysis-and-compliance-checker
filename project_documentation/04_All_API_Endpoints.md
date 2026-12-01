# 04 – DOCUMIND: Complete API Endpoint Reference

> All endpoints are prefixed with `/api`. Base URL: `http://127.0.0.1:8000`
> Interactive testing: `http://127.0.0.1:8000/docs` (Swagger UI)

---

## Complete API Reference Table

| # | Endpoint | Method | Purpose | Input | Output | Router File |
|---|---|---|---|---|---|---|
| 1 | `/api/health` | GET | Server health check | None | Health status JSON | `dashboard.py` |
| 2 | `/api/stats` | GET | Dashboard statistics | None | Counts of docs, pages, words | `dashboard.py` |
| 3 | `/api/documents/upload` | POST | Upload & extract document | `file` (multipart), `document_type` (form) | UploadResponse | `documents.py` |
| 4 | `/api/documents` | GET | List all documents | None | `list[DocumentSummary]` | `documents.py` |
| 5 | `/api/documents/{id}` | GET | Get full document with pages | Path: `id` (UUID) | `DocumentDetail` | `documents.py` |
| 6 | `/api/documents/{id}` | DELETE | Delete document completely | Path: `id` (UUID) | `{"deleted": true, "message": "..."}` | `documents.py` |
| 7 | `/api/documents/{id}/index` | POST | Index document into ChromaDB | Path: `id` (UUID) | `{"status": "indexed", "chunks": 62}` | `documents.py` |
| 8 | `/api/documents/{id}/status` | GET | Get indexing lifecycle status | Path: `id` (UUID) | `{"status": "Indexed", "indexed": true}` | `documents.py` |
| 9 | `/api/documents/{id}/analysis` | GET | Run technical analysis | Path: `id` (UUID) | `DocumentAnalysisReport` | `documents.py` |
| 10 | `/api/documents/{id}/compliance` | GET | Run compliance check | Path: `id` (UUID) | `ComplianceReport` | `documents.py` |
| 11 | `/api/documents/{id}/analysis-full` | GET | Combined analysis + compliance | Path: `id` (UUID) | `{analysis: ..., compliance: ...}` | `documents.py` |
| 12 | `/api/documents/start-analysis` | POST | Batch analysis for selected docs | `{"document_ids": ["uuid1"]}` | `{results: [...]}` | `documents.py` |
| 13 | `/api/chats` | GET | List all conversations | None | `list[ConversationSummary]` | `chats.py` |
| 14 | `/api/chats` | POST | Create new conversation | `{"title": "...", "document_id": "..."}` | `ConversationDetail` | `chats.py` |
| 15 | `/api/chats/{id}` | GET | Get full conversation history | Path: `id` | `ConversationDetail` | `chats.py` |
| 16 | `/api/chats/{id}/messages` | POST | Send message (triggers RAG) | `{"content": "...", "role": "user"}` | `ConversationDetail` | `chats.py` |
| 17 | `/api/chats/{id}/rename` | PUT | Rename conversation | `{"title": "New name"}` | Updated conversation | `chats.py` |
| 18 | `/api/chats/{id}` | DELETE | Delete conversation | Path: `id` | `{"deleted": true}` | `chats.py` |
| 19 | `/api/chats/quick-ask` | POST | One-shot Q&A (no conversation) | `{"question": "...", "document_id": "..."}` | `{answer: ..., evidence: [...]}` | `chats.py` |
| 20 | `/api/chats/retrieve` | POST | Raw retrieval test | `{"query": "...", "doc_id": "..."}` | `list[RetrievedEvidence]` | `chats.py` |
| 21 | `/api/retrieval/test` | POST | Alias retrieval test | Same as above | Same as above | `chats.py` / `main.py` |
| 22 | `/api/analysis/{id}/accept-finding` | POST | Accept a finding | `{"finding_id": "..."}` | Updated analysis | `analysis.py` |
| 23 | `/api/analysis/{id}/reject-finding` | POST | Reject a finding | `{"finding_id": "..."}` | Updated analysis | `analysis.py` |
| 24 | `/api/analysis/{id}/generate-revision` | POST | Generate revised DOCX | `{"accepted_findings": [...], "manual_edits": "..."}` | `RevisionVersionInfo` | `analysis.py` |
| 25 | `/api/revisions/{filename}` | GET | Download revision DOCX | Path: `filename` | DOCX file download | `analysis.py` |

---

## Detailed Explanation of Each Critical Endpoint

---

### 1. GET /api/health

**When called:** When the page loads. The status indicator in the app header calls this.

**JavaScript function:** `checkApiHealth()` in `app.js`

```javascript
// app.js
async function checkApiHealth() {
  await api.health();
  // Sets status dot to green
}
```

**Python handler (dashboard.py):**
```python
@router.get("/health")
def health_check():
    return {"status": "ok", "app": APP_NAME, "version": APP_VERSION}
```

**Example Response:**
```json
{
  "status": "ok",
  "app": "DocuMind — Technical Document Intelligence",
  "version": "1.1.0"
}
```

**How to test in Swagger:** Go to `/docs` → click `GET /api/health` → click "Try it out" → "Execute"

---

### 2. GET /api/stats

**When called:** When the dashboard loads to show document counts.

**JavaScript:** `fetchDashboardStats()` in `dashboard.js`

**Example Response:**
```json
{
  "total_documents": 1,
  "research_papers": 1,
  "technical_documents": 0,
  "processed_documents": 0,
  "total_pages_extracted": 15,
  "total_words_extracted": 6095
}
```

---

### 3. POST /api/documents/upload ⭐ Most Important

**When called:** When user drags a file into the upload area or clicks "Upload".

**JavaScript:** `handleWorkspaceFileSelected()` in `dashboard.js`

```javascript
// dashboard.js (simplified)
async function handleWorkspaceFileSelected(file) {
  const formData = new FormData();
  formData.append('file', file);                     // The file bytes
  formData.append('document_type', 'research_paper'); // Form field
  
  const result = await api.uploadDocument(formData);
  // result.document_id → used for all future calls
}
```

**Python handler:** `upload_document()` in `routers/documents.py`

**Input (multipart/form-data):**
```
file: [binary file content]
document_type: "research_paper" | "technical_document"
```

**What happens inside:**
1. Validate extension → 400 if not in {.pdf, .docx, .txt, .html, .htm}
2. Read bytes, check size ≤ 50 MB → 413 if too large
3. Verify PDF magic bytes if .pdf → 422 if fake PDF
4. Generate UUID: `doc_id = generate_document_id()`
5. Save to `uploads/7b667107-..._Attention_is_all_you_need.pdf`
6. Copy to `reference_documents/research_papers/...`
7. Call `extract_document_text()` → creates `extracted_data/7b667107-....json`
8. Return UploadResponse

**Example Response (HTTP 201):**
```json
{
  "document_id": "7b667107-9c51-4b96-83ce-b51f5eb484bc",
  "message": "Document uploaded and text extracted successfully.",
  "filename": "Attention is all you need.pdf",
  "total_pages": 15,
  "total_words": 6095,
  "total_chars": 38420,
  "document_type": "research_paper",
  "status": "Uploaded - Pending Analysis"
}
```

**Possible errors:**
- `400 Bad Request` — Unsupported file type
- `413 Payload Too Large` — File exceeds 50 MB
- `422 Unprocessable Entity` — File is not a valid PDF

---

### 4. GET /api/documents

**When called:** When Document Library loads or is refreshed.

**JavaScript:** `api.getDocuments()` called by `loadLibraryCatalog()` in `library.js`

**Python handler:** `list_documents()` in `documents.py` → calls `load_all_documents()`

**Example Response:**
```json
[
  {
    "id": "7b667107-9c51-4b96-83ce-b51f5eb484bc",
    "original_filename": "Attention is all you need.pdf",
    "file_size_bytes": 2215244,
    "total_pages": 15,
    "total_words": 6095,
    "upload_time": "2026-11-20T11:30:00Z",
    "document_type": "research_paper",
    "status": "Completed"
  }
]
```

---

### 5. GET /api/documents/{id}

**When called:** When user opens a document in the Document Reader.

**JavaScript:** `renderViewer(docId)` in `viewer.js` → `api.getDocument(id)`

**Example Response:** Returns full `DocumentDetail` including all pages with text content.

---

### 6. DELETE /api/documents/{id} ⭐

**When called:** When user confirms deletion in the modal dialog.

**JavaScript:** `confirmExecuteDelete()` in `library.js` → `api.deleteDocument(id)`

**Python handler:** `delete_document_endpoint()` in `documents.py` → calls:
1. `delete_document(id)` from `pdf_service.py` — removes JSON, uploaded file, cached reports
2. `delete_from_chroma(id)` from `chroma_service.py` — removes all ChromaDB chunks

**Example Response:**
```json
{
  "deleted": true,
  "document_id": "7b667107-...",
  "message": "Document and all associated data deleted successfully."
}
```

**What is NOT deleted:** Other documents, their embeddings, their conversations.

---

### 7. POST /api/documents/{id}/index ⭐

**When called:** When "Start Analysis" is clicked or user clicks "Index" button.

**Python handler:** Calls `index_document_in_chroma(doc_id, filename, pages)`

**What happens:**
1. Load document from `extracted_data/{id}.json`
2. Run `chunk_document_pages()` → creates ~62 chunks for Attention paper
3. Run `collection.add()` → embeds + stores all chunks
4. Update status to "Completed"

**Example Response:**
```json
{
  "status": "indexed",
  "document_id": "7b667107-...",
  "chunks_created": 62,
  "message": "Document indexed into ChromaDB with 62 semantic chunks."
}
```

---

### 8. POST /api/chats/{id}/messages ⭐ RAG Q&A

**When called:** User sends a question in the chatbot panel.

**JavaScript:** `submitRightChatMessage()` in `dashboard.js`

```javascript
// dashboard.js (simplified)
async function submitRightChatMessage(question) {
  const response = await api.sendMessage(currentConversationId, {
    role: "user",
    content: question
  });
  // Display response.messages[last].content in chat panel
}
```

**Python handler (chats.py):**
1. Saves user message to conversation file
2. Calls `retrieve_evidence(question, doc_id)` → `query_chroma()`
3. If passages found: formats them as numbered citations
4. If no passages: returns "Insufficient evidence in the indexed document"
5. Saves assistant reply
6. Returns full updated conversation

**Example request body:**
```json
{
  "role": "user",
  "content": "What is multi-head attention?"
}
```

**Example response content (retrieved passage):**
```
Based on indexed passages from "Attention is all you need.pdf":

[1] (Page 5 — 3.2.2 Multi-Head Attention | Score: 0.617)
"Multi-head attention allows the model to jointly attend to information from 
different representation subspaces at different positions..."

[2] (Page 4 — 3.2.1 Scaled Dot-Product Attention | Score: 0.521)
...

Sources: Attention is all you need.pdf — Pages 5, 4
```

---

### 9. GET /api/documents/{id}/analysis

**When called:** When user clicks "Analysis Report" in the document viewer.

**Returns:** `DocumentAnalysisReport` with:
- `findings` — list of `AnalysisFinding` objects
- `executive_summary` — one paragraph summary
- `missing_sections` — list of section names not found
- `unsupported_claims` — list of flagged claim quotes
- `inconsistencies` — list of ambiguous phrases

---

### 10. GET /api/documents/{id}/compliance

**Returns:** `ComplianceReport` with:
- `compliance_score_percent` — 0-100 score
- `items` — list of 5 `ComplianceItem` objects, each showing: Compliant / Non-Compliant / Missing / Manual Review

---

## Missing / Incomplete APIs

| Feature | Status | Note |
|---|---|---|
| LLM-generated answers | ❌ Not implemented | `llm_service.py` exists but is a stub |
| Trusted reference materials upload | ❌ Not implemented | Collection exists in ChromaDB but no upload endpoint |
| Cross-document retrieval | ❌ Not implemented | Query is currently per-document |
| User authentication / login | ❌ Not implemented | No auth system |
| OCR for image PDFs | ❌ Not implemented | Flagged in code comments as future module |
| Pagination on document list | ❌ Not implemented | Returns all documents at once |

---

## How to Test Any Endpoint in Swagger

1. Run the server: `uvicorn backend.main:app --reload`
2. Open `http://127.0.0.1:8000/docs` in your browser
3. Click on any endpoint
4. Click the **"Try it out"** button
5. Fill in parameters or request body
6. Click **"Execute"**
7. See the actual response below (with HTTP status code)

**Test the health endpoint:**
- `GET /api/health` → "Execute" → see `{"status": "ok", ...}`

**Test upload:**
- `POST /api/documents/upload` → "Try it out" → Choose file → document_type = "research_paper" → "Execute"

**Test retrieval:**
- `POST /api/chats/retrieve` → body: `{"query": "what is self-attention", "doc_id": "7b667107-..."}`
