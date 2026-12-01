# 05 – DOCUMIND: Frontend–Backend Connection

---

## How the Frontend Communicates with the Backend

DOCUMIND uses a **Single-Page Application (SPA)** pattern. There is only one HTML file (`index.html`). JavaScript shows and hides different sections of the page depending on what the user clicks — no page reloads happen.

All communication between the browser and the Python server happens through **HTTP API calls** using the browser's built-in `fetch()` function. These calls are centralised in `frontend/js/api.js`.

---

## The api.js Layer

**File:** `frontend/js/api.js`

This is the **bridge** between the UI and the backend. It is the only file that talks to the server. Every other JS file calls `api.xxx()`.

```javascript
// api.js (simplified structure)
const BASE_URL = "http://127.0.0.1:8000/api";

const api = {
  async health() {
    return fetch(`${BASE_URL}/health`).then(r => r.json());
  },

  async uploadDocument(formData) {
    return fetch(`${BASE_URL}/documents/upload`, {
      method: "POST",
      body: formData     // No Content-Type header — browser sets multipart automatically
    }).then(r => r.json());
  },

  async deleteDocument(id) {
    return fetch(`${BASE_URL}/documents/${id}`, {
      method: "DELETE"
    }).then(r => r.json());
  },

  async sendMessage(convId, message) {
    return fetch(`${BASE_URL}/chats/${convId}/messages`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(message)
    }).then(r => r.json());
  }
};

window.api = api;  // Make available to all other JS files
```

---

## Page-by-Page Connection Map

### 1. Dashboard Page (dashboard.js)

#### Upload Action

| Step | What Happens |
|---|---|
| User drags file onto upload area | HTML `ondrop` event fires |
| `handleWorkspaceFileSelected(file)` runs | Creates `FormData`, shows progress bar |
| `api.uploadDocument(formData)` called | `POST /api/documents/upload` |
| Backend extracts text, returns `document_id` | JSON response arrives |
| `selectDocumentForAnalysis(doc_id)` called | Updates workspace with the new doc |

```javascript
// dashboard.js (simplified)
async function handleWorkspaceFileSelected(file) {
  const formData = new FormData();
  formData.append('file', file);
  formData.append('document_type', 'research_paper');
  
  showProgressBar();
  const result = await api.uploadDocument(formData);  // → POST /api/documents/upload
  hideProgressBar();
  
  currentDocumentId = result.document_id;
  showToast(`"${result.filename}" uploaded — ${result.total_pages} pages extracted`, 'success');
}
```

#### Start Analysis Action

```javascript
// dashboard.js
async function triggerStartAnalysis() {
  // 1. Index document into ChromaDB
  await api.indexDocument(currentDocumentId);  // → POST /api/documents/{id}/index
  
  // 2. Run technical analysis
  const analysis = await api.getAnalysis(currentDocumentId);  // → GET /api/documents/{id}/analysis
  
  // 3. Run compliance check
  const compliance = await api.getCompliance(currentDocumentId);  // → GET /api/documents/{id}/compliance
  
  // 4. Display results in the UI panels
  renderAnalysisResults(analysis);
  renderComplianceResults(compliance);
}
```

#### Chatbot Question Action (Right Panel)

```javascript
// dashboard.js
async function submitRightChatMessage(question) {
  if (!currentConversationId) {
    // Create a new conversation first
    const conv = await api.createConversation({    // → POST /api/chats
      title: "Document Analysis Chat",
      document_id: currentDocumentId
    });
    currentConversationId = conv.id;
  }
  
  // Send user message → triggers RAG retrieval
  const response = await api.sendMessage(currentConversationId, {  // → POST /api/chats/{id}/messages
    role: "user",
    content: question
  });
  
  // Display the last message (assistant reply) in the chat panel
  const lastMsg = response.messages[response.messages.length - 1];
  appendChatBubble(lastMsg.role, lastMsg.content);
}
```

---

### 2. Document Library Page (library.js)

#### Load Library

```javascript
// library.js
async function loadLibraryCatalog() {
  libDocs = await api.getDocuments();   // → GET /api/documents
  renderLibraryRows();                   // Build the table from libDocs
}
```

#### Open Document

```javascript
// library.js
// Clicking the document filename:
onclick="navigateTo('viewer', '${d.id}')"
// navigateTo() in app.js calls renderViewer(docId)
// renderViewer calls: api.getDocument(id) → GET /api/documents/{id}
```

#### Delete Document Flow

```javascript
// library.js
function promptDeleteDocument(docId) {
  pendingDeleteDocId = docId;
  // Show modal with filename and confirm/cancel buttons
  document.getElementById('delete-doc-modal').style.display = 'flex';
}

async function confirmExecuteDelete() {
  const res = await api.deleteDocument(pendingDeleteDocId);  // → DELETE /api/documents/{id}
  closeDeleteDocModal();
  showToast(res.message, 'success');
  await loadLibraryCatalog();  // Refresh the table
}
```

---

### 3. Document Viewer Page (viewer.js)

```javascript
// viewer.js
async function renderViewer(docId) {
  const doc = await api.getDocument(docId);  // → GET /api/documents/{id}
  // doc.pages → array of PageContent objects
  // Render each page as a text card
  
  // Load analysis if available
  const analysis = await api.getAnalysis(docId);  // → GET /api/documents/{id}/analysis
  renderFindings(analysis.findings);
}
```

---

### 4. App-Level Utilities (app.js)

```javascript
// app.js — Page router
function navigateTo(page, data = null) {
  // Hide all .page-view divs
  // Show the target div: document.getElementById(`page-${page}`)
  // Call the render function: renderDashboard(), renderLibrary(), renderViewer()
}

// app.js — Toast notifications
function showToast(message, type = 'info') {
  // Creates a temporary notification div
  // Auto-removes after 3.5 seconds
}

// app.js — Utilities
function formatFileSize(bytes) { ... }  // 2215244 → "2.1 MB"
function formatDate(isoString) { ... }  // "2026-11-20T..." → "20 Nov 2026"
function escapeHtml(text) { ... }       // Prevents XSS attacks in displayed text
```

---

## Full Click-to-Backend Flow Summary

| User Action | JS Function | JS File | API Call | Python Router | Python Service |
|---|---|---|---|---|---|
| Page load | `checkApiHealth()` | `app.js` | `GET /api/health` | `dashboard.py` | — |
| Upload file | `handleWorkspaceFileSelected()` | `dashboard.js` | `POST /api/documents/upload` | `documents.py` | `pdf_service.extract_document_text()` |
| Start Analysis | `triggerStartAnalysis()` | `dashboard.js` | `POST /api/documents/{id}/index` | `documents.py` | `chroma_service.index_document_in_chroma()` |
| View analysis | `triggerStartAnalysis()` | `dashboard.js` | `GET /api/documents/{id}/analysis` | `documents.py` | `analysis_service.analyze_technical_document()` |
| Ask question | `submitRightChatMessage()` | `dashboard.js` | `POST /api/chats/{id}/messages` | `chats.py` | `chat_service.retrieve_evidence()` |
| Open Library | `navigateTo('document-library')` | `app.js` | `GET /api/documents` | `documents.py` | `pdf_service.load_all_documents()` |
| Open Document | `renderViewer(id)` | `viewer.js` | `GET /api/documents/{id}` | `documents.py` | `pdf_service.load_document()` |
| Delete Document | `confirmExecuteDelete()` | `library.js` | `DELETE /api/documents/{id}` | `documents.py` | `pdf_service.delete_document()` + `chroma_service.delete_from_chroma()` |
| Load stats | `fetchDashboardStats()` | `dashboard.js` | `GET /api/stats` | `dashboard.py` | `pdf_service.compute_stats()` |

---

## Important Frontend Concepts

### Single-Page Application (SPA)

Traditional websites load a new HTML page for every click. DOCUMIND is an SPA — there is only one `index.html`. When you navigate to Library, JavaScript hides the dashboard div and shows the library div. The URL never changes. This makes the app feel fast.

### fetch() API

`fetch()` is the modern browser function for making HTTP requests.

```javascript
// Basic fetch pattern used throughout DOCUMIND
const response = await fetch("http://127.0.0.1:8000/api/health");
const data = await response.json();  // Parse JSON response body
console.log(data.status);            // "ok"
```

### async / await

```javascript
// Without async/await (callback hell):
fetch(url).then(r => r.json()).then(data => { doSomething(data) });

// With async/await (readable):
async function myFunction() {
  const data = await api.getDocuments();  // Wait for the response
  renderTable(data);                       // Then use it
}
```

`await` pauses the function until the network request completes. The page does NOT freeze — the browser continues handling other events while waiting.

### escapeHtml() — Security

```javascript
// app.js
function escapeHtml(text) {
  return String(text)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}
```

This prevents XSS (Cross-Site Scripting) attacks. If a document filename contained `<script>alert('hacked')</script>`, escapeHtml() would render it as harmless visible text instead of executing it.
