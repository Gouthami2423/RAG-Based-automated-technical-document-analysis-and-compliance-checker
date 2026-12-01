# 01 – DOCUMIND: Project Overview

---

## 1. What Is DOCUMIND?

**DOCUMIND** (Document Intelligence) is a **RAG-Based Automated Technical Document Analysis and Compliance Checker**.

It is a web application where a user can:
- Upload a technical document or research paper (PDF, DOCX, TXT, HTML)
- Automatically extract text from it, page by page
- Index the extracted text into a **vector database (ChromaDB)** using **semantic embeddings**
- Ask natural language questions about the document
- Receive **cited, page-accurate answers** retrieved directly from the document
- Get an automated **technical analysis report** (missing sections, unsupported claims, ambiguous terms)
- Get a **compliance report** checking if the document satisfies standard engineering requirements

---

## 2. What Problem Does It Solve?

Engineers, researchers, and technical reviewers deal with long documents every day. Reading a 50-page PDF to find one specific answer wastes hours. Manual compliance checking is tedious and error-prone.

DOCUMIND solves three problems:

| Problem | DOCUMIND Solution |
|---|---|
| "Where is this information in my 80-page report?" | Semantic search retrieves the exact passage with page number |
| "Does my document follow the standard?" | Compliance checker evaluates 5 engineering requirements |
| "Is anything missing or vaguely written?" | Analysis engine flags missing sections and ambiguous claims |

---

## 3. Why Is RAG Used?

**RAG = Retrieval-Augmented Generation**

Normal chatbots guess answers from their training data. They can hallucinate (make up information).

RAG works differently:
1. First it **retrieves** relevant passages directly from your uploaded document
2. Then it **presents those passages** as the answer with citations

> **In DOCUMIND's current Week 3 implementation**, the system is retrieval-only. The retrieved passages are returned directly as the answer. LLM-based answer generation (the "Generation" part of RAG) is planned for Week 4.

This means every answer is grounded in your actual document. The system refuses to answer questions where the document does not contain relevant content.

---

## 4. Who Can Use This Application?

| User Type | Use Case |
|---|---|
| Research students | Query research papers quickly |
| Engineers | Check if technical specs meet standards |
| Project reviewers | Identify missing or vague sections |
| Internship students | Demonstrate an end-to-end AI document system |

---

## 5. The Complete Workflow

```
User uploads PDF/DOCX/TXT/HTML
        ↓
Text extracted page-by-page (pdf_service.py)
        ↓
Text split into semantic chunks (chroma_service.py → chunk_document_pages())
        ↓
Chunks embedded using all-MiniLM-L6-v2 (ONNXMiniLM_L6_V2, 384 dimensions)
        ↓
Embeddings + metadata stored in ChromaDB (uploaded_documents collection)
        ↓
User asks a question in the chat panel
        ↓
Question embedded using the same model
        ↓
ChromaDB similarity search (cosine distance)
        ↓
Top passages with score ≥ 0.20 retrieved
        ↓
Page numbers and section names attached as citations
        ↓
Answer shown to user with document references
```

---

## 6. All Available Features

| Feature | Status |
|---|---|
| Upload PDF, DOCX, TXT, HTML (up to 50 MB) | ✅ Implemented |
| Page-by-page text extraction | ✅ Implemented |
| Section-aware semantic chunking | ✅ Implemented |
| ChromaDB vector indexing (384-dim embeddings) | ✅ Implemented |
| RAG-based question answering with citations | ✅ Implemented (retrieval-only) |
| Insufficient evidence detection | ✅ Implemented |
| Technical document analysis report | ✅ Implemented |
| Compliance evaluation (5 ISO/IEEE requirements) | ✅ Implemented |
| DOCX revision export | ✅ Implemented |
| Document Library (Table + Grid view) | ✅ Implemented |
| Search, sort, filter in Document Library | ✅ Implemented |
| Delete document with full cleanup | ✅ Implemented |
| Conversation / Chat history management | ✅ Implemented |
| Dashboard with stats and workspace | ✅ Implemented |
| Settings page | ✅ Implemented |
| LLM-based answer generation | ❌ Planned (Week 4) |
| OCR for scanned PDFs | ❌ Planned |

---

## 7. Technologies and Libraries

| Technology | Version | Why It Is Used |
|---|---|---|
| **Python** | 3.10+ | Main backend language. Fast, readable, excellent AI library support |
| **FastAPI** | 0.163.1 | Modern async web framework. Auto-generates Swagger docs. Type-safe |
| **Uvicorn** | 0.54.0 | ASGI server that runs the FastAPI app |
| **PyMuPDF (pymupdf)** | 2.1 | Extract text from PDF files page-by-page. Industry standard |
| **python-docx** | — | Extract text from Word .docx files |
| **BeautifulSoup4** | — | Parse and clean HTML files |
| **ChromaDB** | — | Local persistent vector database for semantic search |
| **ONNXMiniLM_L6_V2** | — | Offline 384-dim sentence embedding model (all-MiniLM-L6-v2) |
| **Pydantic** | 2.14.3 | Data validation and schema definitions |
| **python-dotenv** | 1.2.4 | Load environment variables from .env file |
| **python-multipart** | 0.0.34 | Required for file upload (multipart/form-data) |
| **Vanilla JavaScript** | — | Frontend, no framework. Keeps the app lightweight |
| **Lucide Icons** | CDN | Clean professional icon set |

---

## 8. Architecture Diagram

```
┌─────────────────────────────────────────────────────────────────┐
│                     USER'S BROWSER                              │
│  index.html + styles.css                                        │
│  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐           │
│  │app.js    │ │dashboard │ │library.js│ │viewer.js │           │
│  │(router)  │ │.js       │ │          │ │          │           │
│  └──────────┘ └──────────┘ └──────────┘ └──────────┘           │
│          │          │                                           │
│          └──────────┴──── api.js (HTTP fetch) ─────────┐       │
└──────────────────────────────────────────────────────── │ ──────┘
                                                          │ HTTP
┌──────────────────────────────────────────────────────── │ ──────┐
│               FASTAPI SERVER (uvicorn)                   │       │
│                                                          ↓       │
│   backend/main.py ──────────────────────────────────────        │
│        │                                                         │
│        ├── routers/documents.py  → /api/documents/...           │
│        ├── routers/chats.py      → /api/chats/...               │
│        ├── routers/analysis.py   → /api/analysis/...            │
│        └── routers/dashboard.py  → /api/health, /api/stats      │
│                   │                                              │
│        ┌──────────┼──────────┐                                   │
│        ↓          ↓          ↓                                   │
│   pdf_service  chroma_service  analysis_service                  │
│   (extract)    (embed+index)   (analyse+compliance)             │
│        │          │          │                                   │
└────────│──────────│──────────│───────────────────────────────────┘
         │          │          │
   ┌─────┘    ┌─────┘          └─────────────────┐
   ↓          ↓                                   ↓
uploads/   chroma_db/                      extracted_data/
(raw PDFs) (vector embeddings)             (JSON: text + metadata)
```

---

## 9. Project Location

```
Project Root: c:\Users\GOUTHAMI\Desktop\RAG project\
Server URL:   http://127.0.0.1:8000
Frontend URL: http://127.0.0.1:8000/app/index.html
Swagger Docs: http://127.0.0.1:8000/docs
```
