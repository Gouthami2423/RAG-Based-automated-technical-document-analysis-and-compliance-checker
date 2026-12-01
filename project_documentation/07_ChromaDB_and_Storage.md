# 07 – DOCUMIND: ChromaDB and File Storage

---

## What Is ChromaDB?

**ChromaDB** is an **open-source vector database** designed specifically for AI applications.

Think of it as a special kind of database that stores not just text, but also the **mathematical meaning** of that text as a vector (array of numbers). When you search, it finds results based on **semantic similarity** rather than exact keyword matching.

**Why ChromaDB was chosen for DOCUMIND:**

| Reason | Explanation |
|---|---|
| **Local / offline** | No cloud account, no API key, no data leaves your computer |
| **Persistent** | Survives server restarts (data saved to disk in `chroma_db/`) |
| **Easy Python API** | Simple `collection.add()` and `collection.query()` calls |
| **Built-in embeddings** | Can use our ONNX model directly |
| **Free** | No licence or usage cost |

---

## What Is a Vector / Embedding?

An **embedding** is a list of 384 floating-point numbers that represents the *meaning* of a piece of text.

```
Text: "The Transformer model uses self-attention"
Embedding: [0.0421, -0.1823, 0.3514, 0.0092, -0.2714, 0.1891, ..., 0.1143]
            ←────────────────── 384 numbers ──────────────────────────────→
```

**Key property:** Texts with similar meaning get similar numbers:
```
"What is self-attention?"         → [0.0421, -0.1823, 0.3514, ...]
"Define the attention mechanism"  → [0.0419, -0.1801, 0.3498, ...]  ← very similar!
"Python list comprehension"       → [0.9123,  0.4521, -0.2341, ...] ← very different!
```

This allows the system to find relevant content even when the user's exact words do not appear in the document.

---

## Embedding Model Details

| Property | Value |
|---|---|
| Model name | `all-MiniLM-L6-v2` |
| ChromaDB class | `ONNXMiniLM_L6_V2` |
| Dimensions | 384 |
| Runs locally | Yes (ONNX runtime, no GPU needed) |
| Needs internet | No |
| Language | English (primarily) |
| Based on | BERT architecture, fine-tuned on sentence similarity |

**How it loads:**
```python
# backend/services/chroma_service.py
from chromadb.utils import embedding_functions

_embedding_fn = embedding_functions.ONNXMiniLM_L6_V2()
# First load: downloads/caches ONNX model files locally
# Subsequent loads: uses cached version instantly
```

---

## ChromaDB Collections in DOCUMIND

A **collection** in ChromaDB is like a **table** in a traditional database. Each collection holds its own set of documents, embeddings, and metadata.

DOCUMIND has two collections:

### Collection 1: `uploaded_documents`

```python
client.get_or_create_collection(
    name="uploaded_documents",
    embedding_function=ONNXMiniLM_L6_V2(),
    metadata={"hnsw:space": "cosine",
               "description": "User uploaded multi-format technical documents"}
)
```

**Current state:** 62 chunks (from "Attention Is All You Need.pdf")

**What is stored per chunk:**
```
ID:       "7b667107-9c51-4b96-83ce-b51f5eb484bc-chunk-23"
Text:     "Multi-head attention allows the model to jointly attend to..."
Embedding: [0.0421, -0.1823, ..., 0.1143]  ← 384 numbers (not shown in full)
Metadata: {
    "doc_id":         "7b667107-9c51-4b96-83ce-b51f5eb484bc",
    "filename":       "Attention is all you need.pdf",
    "page_number":    5,
    "section_name":   "3.2.2 Multi-Head Attention",
    "section_type":   "body",
    "chunk_index":    23,
    "word_count":     138
}
```

### Collection 2: `trusted_reference_materials`

```python
client.get_or_create_collection(
    name="trusted_reference_materials",
    embedding_function=ONNXMiniLM_L6_V2(),
    metadata={"description": "Trusted standards, datasheets, and specifications"}
)
```

**Current state:** Empty. This collection is intended for guide-approved reference standards that documents should be compared against. No upload endpoint exists yet — this is a future feature.

---

## How Similarity Search Works

ChromaDB uses the **HNSW (Hierarchical Navigable Small World)** algorithm for fast approximate nearest-neighbour search.

**Distance metric:** Cosine distance (`hnsw:space: "cosine"`)

```
Cosine Distance = 1 - cos(angle between two vectors)
Cosine Similarity = 1 - Cosine Distance = cos(angle)

If angle = 0°  → cos = 1.0 → similarity = 1.0 (identical meaning)
If angle = 90° → cos = 0.0 → similarity = 0.0 (unrelated)
If angle = 180°→ cos = -1.0 → similarity = -1.0 (opposite)
```

**In DOCUMIND:**
```python
results = collection.query(query_texts=["What is self-attention?"], n_results=5)
# returns: distances = [0.383, 0.408, 0.479, ...]
# similarity = 1 - distance = [0.617, 0.592, 0.521, ...]
```

---

## Storage Paths

### ChromaDB Storage

```
RAG project/
└── chroma_db/           ← ChromaDB PersistentClient root
    ├── chroma.sqlite3   ← SQLite database with collection metadata and chunk text
    └── [binary files]   ← HNSW index (vector search index), stored in ChromaDB format
```

**How persistence works:** `chromadb.PersistentClient(path=str(CHROMA_DB_DIR))` automatically saves all data to disk after every `add()` or `delete()` call. When the server restarts, the same `PersistentClient` reads from the same directory and all data is immediately available.

---

### File Storage

#### uploads/ Directory

```
uploads/
└── 7b667107-9c51-4b96-83ce-b51f5eb484bc_Attention_is_all_you_need.pdf
     ↑ UUID                               ↑ sanitised original filename
```

**Purpose:** Permanent storage of the original uploaded file.
**Naming:** `{uuid}_{safe_filename}` where safe_filename has special chars replaced with underscores.
**Who reads it:** `pdf_service.py` reads it for extraction. The router also reads it for re-analysis.

#### extracted_data/ Directory

```
extracted_data/
├── 7b667107-9c51-4b96-83ce-b51f5eb484bc.json               ← Full document text
├── 7b667107-9c51-4b96-83ce-b51f5eb484bc_analysis.json      ← Cached analysis report
└── 7b667107-9c51-4b96-83ce-b51f5eb484bc_compliance.json    ← Cached compliance report
```

**Main JSON structure:**
```json
{
  "id": "7b667107-9c51-4b96-83ce-b51f5eb484bc",
  "original_filename": "Attention is all you need.pdf",
  "file_size_bytes": 2215244,
  "total_pages": 15,
  "total_chars": 38420,
  "total_words": 6095,
  "upload_time": "2026-11-20T11:30:00Z",
  "document_type": "research_paper",
  "status": "Completed",
  "pages": [
    {
      "page_number": 1,
      "text": "Abstract\nThe dominant sequence transduction...",
      "char_count": 2156,
      "word_count": 398,
      "has_text": true
    },
    ... 14 more pages
  ]
}
```

This JSON file IS the "flat-file database" for DOCUMIND. There is no SQL database. Each document is one JSON file, identified by its UUID.

#### chats_data/ Directory

```
chats_data/
├── 086d0e47-22bd-4241-a015-10ea9c165f22.json
├── 14571acb-4100-4ae9-b6a6-4da893870566.json
└── ... (20 conversation files currently)
```

**Structure of each chat JSON:**
```json
{
  "id": "086d0e47-...",
  "title": "Attention Paper Analysis",
  "document_id": "7b667107-...",
  "created_at": "2026-11-20T12:00:00Z",
  "messages": [
    {"role": "user", "content": "What is multi-head attention?", "timestamp": "..."},
    {"role": "assistant", "content": "[1] (Page 5 — Score: 0.617)...", "timestamp": "..."}
  ]
}
```

---

## Document ID Management

Every document gets a UUID (Universally Unique Identifier) generated by Python's `uuid.uuid4()`.

**Example ID:** `7b667107-9c51-4b96-83ce-b51f5eb484bc`

This same ID is used consistently across:
| Location | How ID Is Used |
|---|---|
| `uploads/` | Filename prefix: `{id}_filename.pdf` |
| `extracted_data/` | JSON filename: `{id}.json` |
| `extracted_data/` | Analysis cache: `{id}_analysis.json` |
| `extracted_data/` | Compliance cache: `{id}_compliance.json` |
| `chroma_db/` | Metadata field: `{"doc_id": id}` on every chunk |
| `revisions/` | Filename uses first 8 chars: `Revised_{id[:8]}_v1.docx` |
| `reference_documents/` | Filename prefix: `{id}_filename.pdf` |

---

## Document Deletion — Complete Cleanup

When `DELETE /api/documents/{id}` is called:

**Step 1 — pdf_service.delete_document(id):**
```python
# 1. Delete main JSON
EXTRACTED_DATA_DIR / f"{id}.json"

# 2. Delete cached reports
EXTRACTED_DATA_DIR / f"{id}_analysis.json"
EXTRACTED_DATA_DIR / f"{id}_compliance.json"

# 3. Delete uploaded file
UPLOAD_DIR.glob(f"{id}*")

# 4. Delete reference copies
RESEARCH_PAPERS_DIR.glob(f"{id}*")
TECHNICAL_DOCS_DIR.glob(f"{id}*")

# 5. Delete revision files
REVISIONS_DIR.glob(f"{id}*")
REVISIONS_DIR.glob(f"Revised_{id[:8]}*")
```

**Step 2 — chroma_service.delete_from_chroma(id):**
```python
collection = get_uploaded_collection()
collection.delete(where={"doc_id": id})
# Removes ONLY the chunks belonging to this document
# All other documents' chunks are untouched
```

**Verification:** After deletion, running `collection.count()` returns the previous count minus the deleted document's chunk count.

---

## Duplicate Prevention

Before indexing a document, existing chunks for the same `doc_id` are deleted:

```python
# backend/services/chroma_service.py → index_document_in_chroma()
collection.delete(where={"doc_id": doc_id})
# This runs BEFORE collection.add()
# So re-indexing a document always results in exactly one copy of its chunks
```

This means you can safely click "Index" multiple times without creating duplicates.

---

## Page Number Preservation

Page numbers are stored as metadata on every chunk:

```python
metadata = {
    "page_number": page.page_number,  # e.g., 5
    ...
}
```

When a chunk is retrieved, its `page_number` is immediately available without re-reading the original PDF. This allows the citation system to show "Page 5" without any extra work.

For DOCX/TXT/HTML documents (which have no real pages), "page number" refers to the virtual 350-word page assigned during `_paginate_text_blocks()`.

---

## Actual Numbers for the Attention Paper

| Metric | Value |
|---|---|
| Document ID | `7b667107-9c51-4b96-83ce-b51f5eb484bc` |
| PDF pages | 15 |
| Total words | 6,095 |
| Total chars | 38,420 |
| ChromaDB chunks | 62 |
| Chunk target size | 140 words |
| Overlap | 20 words |
| Embedding dimensions | 384 |
| Collection | `uploaded_documents` |
| Similarity threshold | 0.20 |
