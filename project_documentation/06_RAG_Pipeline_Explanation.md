# 06 – DOCUMIND: RAG Pipeline Explanation

---

## What Is RAG?

**RAG = Retrieval-Augmented Generation**

It is a technique that makes AI systems answer questions using information from a specific document, rather than from general training data.

```
Normal Chatbot:
  User: "What is multi-head attention?"
  Bot: [Answers from training data — may be outdated or hallucinated]

RAG Chatbot:
  User: "What is multi-head attention?"
  System: [Searches YOUR uploaded document for the relevant passage]
  Bot: "According to Page 5 of your document: 'Multi-head attention allows...'"
```

> **DOCUMIND Status:** Currently implements the **Retrieval** stage fully. The **Generation** stage (using an LLM to synthesise an answer from passages) is planned for Week 4. Right now, retrieved passages are returned directly as the answer.

---

## The Complete RAG Pipeline

### Stage 1 — Document Ingestion

**What it means:** The user uploads a file and the system accepts it.

**Why it is needed:** The system must receive a valid document before processing.

**Python file:** `backend/routers/documents.py`
**Function:** `upload_document()`

**What enters:** A binary file (multipart/form-data HTTP request)
**What leaves:** A UUID (document ID), saved file on disk

**Practical example:**
- User uploads `Attention is all you need.pdf` (2.1 MB)
- System assigns ID: `7b667107-9c51-4b96-83ce-b51f5eb484bc`
- File saved to: `uploads/7b667107-..._Attention_is_all_you_need.pdf`

---

### Stage 2 — Text Extraction

**What it means:** Converting the binary PDF/DOCX/TXT/HTML into readable plain text.

**Why it is needed:** You cannot search a PDF binary file. You need the actual text.

**Python file:** `backend/services/pdf_service.py`
**Function:** `extract_document_text()` → dispatches to format-specific extractors

**What enters:** File path on disk, document ID, filename
**What leaves:** `DocumentDetail` object with a list of `PageContent` objects, saved as JSON

```python
# For the Attention Is All You Need PDF:
doc.pages = [
    PageContent(page_number=1, text="Abstract\nThe dominant sequence...", char_count=2156, word_count=398, has_text=True),
    PageContent(page_number=2, text="1 Introduction\nRecurrent neural...", char_count=2890, word_count=510, has_text=True),
    # ... 15 pages total
]
```

**Saved to:** `extracted_data/7b667107-9c51-4b96-83ce-b51f5eb484bc.json`

**For PDFs:** PyMuPDF reads each page's character objects and reconstructs text in reading order.

**For DOCX/TXT/HTML:** Text blocks are grouped into virtual 350-word "pages" using `_paginate_text_blocks()`.

**Edge cases handled:**
- Image-only pages (no text layer) → flagged with `has_text=False`, message: "[Page X — image-only]"
- Corrupted PDFs → raises `ValueError`, returned as HTTP 422
- UTF-8 decode failure (TXT/HTML) → retries with `latin-1` encoding

---

### Stage 3 — Text Preprocessing

**What it means:** Cleaning the raw text before chunking.

**Why it is needed:** Raw PDF extraction often contains extra whitespace, page headers/footers, and noise.

**Python file:** `backend/services/chroma_service.py`
**Inside:** `chunk_document_pages()`

**What is done:**
- Strip lines with `.strip()`
- Skip lines shorter than 3 characters
- Detect and label section headings using `HEADING_PATTERNS` regex

---

### Stage 4 — Text Chunking

**What it means:** Splitting the full document text into smaller, meaningful pieces.

**Why it is needed:** You cannot embed an entire 15-page document as one vector — the meaning would be too diluted. Small chunks represent specific ideas that can be matched against specific questions.

**Python file:** `backend/services/chroma_service.py`
**Function:** `chunk_document_pages()`

**Parameters:**
- `target_chunk_words = 140` — Target chunk size (~140 words)
- `overlap_words = 20` — Words carried over from previous chunk

**Practical example for Attention paper:**
```
Page 1 text → about 400 words
Chunk 1: "Abstract\nThe dominant sequence transduction models... [140 words]"
Chunk 2: "...rely on complex recurrent... [starts with 20 overlapping words from Chunk 1, then 120 new words]"

Page 2 → heading "1 Introduction" detected → new chunk starts at heading boundary
Chunk 3: "1 Introduction\nRecurrent neural networks... [140 words]"
```

**Result for Attention paper:** 62 chunks from 15 pages (average ~4 chunks per page).

---

### Stage 5 — Chunk Size and Overlap Explained

**Chunk size = 140 words:**
- Too small (20 words): Each chunk has too little context. "attention mechanism" without its surrounding explanation is meaningless.
- Too large (500 words): Too many different ideas in one chunk. When you search for "positional encoding", a 500-word chunk about both attention and positional encoding might rank lower than a 140-word chunk focused purely on positional encoding.
- 140 words ≈ 2-3 paragraphs — enough for complete ideas.

**Overlap = 20 words:**
- Without overlap, a sentence cut at a chunk boundary would be incomplete in both chunks.
- With overlap, the last 20 words of chunk N become the first 20 words of chunk N+1.
- This ensures no sentence is completely lost.

---

### Stage 6 — Embedding Model

**What it means:** Converting each text chunk into a 384-dimensional number vector.

**Why it is needed:** Computers cannot understand text directly. Vectors (arrays of numbers) allow mathematical comparison. Texts with similar meaning get similar vectors.

**Python file:** `backend/services/chroma_service.py`
**Function:** `get_embedding_function()` → `ONNXMiniLM_L6_V2()`

**Model:** `all-MiniLM-L6-v2` (a Sentence Transformer model)
- Runs locally on CPU via ONNX (no GPU, no internet, no API key)
- Output: 384 floating-point numbers per text
- Based on: BERT architecture, fine-tuned on sentence similarity tasks

**Example:**
```
Text: "Multi-head attention allows the model to attend to different subspaces"
Embedding: [0.0421, -0.1823, 0.3514, 0.0092, -0.2714, ..., 0.1143]
            ← 384 numbers →
```

---

### Stage 7 — ChromaDB Collection Creation

**What it means:** Setting up the "filing system" in the vector database.

**Why it is needed:** ChromaDB needs a named collection to store and retrieve vectors.

**Python file:** `backend/services/chroma_service.py`
**Function:** `get_uploaded_collection()`

```python
_uploaded_collection = client.get_or_create_collection(
    name="uploaded_documents",           # Collection name
    embedding_function=fn,               # ONNXMiniLM_L6_V2
    metadata={"hnsw:space": "cosine"}    # Use cosine distance metric
)
```

**Two collections in DOCUMIND:**
| Collection Name | Purpose | Current State |
|---|---|---|
| `uploaded_documents` | All user-uploaded documents | 62 chunks (Attention paper) |
| `trusted_reference_materials` | Guide-approved standards | Empty (future use) |

---

### Stage 8 — Vector Storage

**What it means:** Storing the chunk text, its embedding, and its metadata in ChromaDB.

**Python file:** `backend/services/chroma_service.py`
**Function:** `index_document_in_chroma()`

```python
collection.add(
    ids=["7b667107-chunk-0", "7b667107-chunk-1", ...],    # Unique IDs
    documents=["Abstract\nThe dominant...", "..."],          # Actual text
    metadatas=[
        {
            "doc_id": "7b667107-9c51-4b96-83ce-b51f5eb484bc",
            "filename": "Attention is all you need.pdf",
            "page_number": 1,
            "section_name": "Abstract",
            "section_type": "abstract",
            "chunk_index": 0,
            "word_count": 138
        },
        # ... 61 more metadata dicts
    ]
)
```

ChromaDB automatically calls the embedding function on the `documents` list and stores the resulting 384-dim vectors.

**Duplicate prevention:**
```python
# Before adding new chunks, delete existing ones for this document:
collection.delete(where={"doc_id": doc_id})
```
This prevents the same document being indexed twice.

---

### Stage 9 — Query Processing

**What it means:** Receiving the user's question and preparing it for search.

**Python file:** `backend/services/chat_service.py`
**Function:** `retrieve_evidence(question, doc_id)`

**What enters:** A natural language question string
**What happens:** The question is passed to ChromaDB for embedding (using the same model)

```
User question: "What is the role of positional encoding?"
```

---

### Stage 10 — Query Embedding

**What it means:** Converting the user's question into a 384-dim vector.

**Why same model:** The question vector and chunk vectors must be in the same "vector space" for comparison to be meaningful. Using different embedding models would give incomparable vectors.

**Python file:** `backend/services/chroma_service.py`
**Inside:** `query_chroma()` — ChromaDB calls the same `ONNXMiniLM_L6_V2` automatically on `query_texts`

---

### Stage 11 — Similarity Search

**What it means:** Finding the stored chunks whose vectors are most similar to the question vector.

**Algorithm:** Cosine similarity via HNSW (Hierarchical Navigable Small World) index

**Python file:** `backend/services/chroma_service.py`
**Function:** `query_chroma()`

```python
results = collection.query(
    query_texts=["What is the role of positional encoding?"],
    n_results=5,                              # Return top 5 matches
    where={"doc_id": "7b667107-..."},         # Only search this document
)
```

**How cosine similarity works:**
- Two vectors at 0° angle → cosine distance = 0 → similarity = 1.0 (identical meaning)
- Two vectors at 90° angle → cosine distance = 1 → similarity = 0.0 (unrelated)
- Two vectors at 180° → cosine distance = 2 → similarity = -1.0 (opposite meaning)
- Formula: `similarity = 1 - distance`

---

### Stage 12 — Relevance Threshold

**What it means:** Filtering out results that are not relevant enough.

**Why it is needed:** Even the best-matching chunk might not actually answer the question. A threshold prevents the system from returning irrelevant text just because it was the "least bad" match.

**Python file:** `backend/services/chroma_service.py`
**Inside:** `query_chroma()`

```python
min_score = 0.20  # Only return results with similarity ≥ 0.20

for i, text in enumerate(results["documents"][0]):
    distance = results["distances"][0][i]
    score = 1.0 - distance
    if score >= min_score:               # Threshold check
        passages.append(...)
```

**Actual test results (9-question verification):**
| Question | Top Score | Verdict |
|---|---|---|
| What is self-attention? | 0.617 | PASS |
| Positional encoding role? | 0.695 | PASS |
| Advantages over RNN? | 0.592 | PASS |
| Apollo 11 trajectory? | No results ≥ 0.20 | PASS (correctly refused) |

---

### Stage 13 — Document Filtering

**What it means:** Restricting search to a specific document.

**Python file:** `backend/services/chroma_service.py`

```python
where_filter = {"doc_id": doc_id}  if doc_id else {}
```

When a user asks a question in a conversation linked to the Attention paper, only the Attention paper's 62 chunks are searched. Other documents' chunks are not touched.

---

### Stage 14 — Retrieved Passages with Citations

**What it means:** Formatting the retrieved chunks with page numbers and section names.

**Python file:** `backend/services/chat_service.py`
**Function:** `retrieve_evidence()`

```python
# Each passage becomes a RetrievedEvidence object:
RetrievedEvidence(
    text="Multi-head attention allows the model to jointly attend...",
    page_number=5,
    section_name="3.2.2 Multi-Head Attention",
    similarity_score=0.617,
    doc_id="7b667107-...",
    filename="Attention is all you need.pdf"
)
```

**How citations are formatted in the response:**
```
[1] (Page 5 — 3.2.2 Multi-Head Attention | Score: 0.617)
"Multi-head attention allows the model to jointly attend to information 
from different representation subspaces at different positions."

[2] (Page 4 — 3.2.1 Scaled Dot-Product Attention | Score: 0.521)
"...The two most commonly used attention functions are additive attention 
and dot-product attention..."

Sources: Attention is all you need.pdf — Pages 5, 4
```

---

### Stage 15 — Insufficient Evidence Handling

**What it means:** When no passage meets the minimum similarity threshold, the system refuses to answer rather than making something up.

**Python file:** `backend/services/chat_service.py`

```python
if not passages:
    return "⚠️ Insufficient evidence in the indexed document to answer this question."
```

**Example:**
- Question: "What is the trajectory of Apollo 11?"
- Result: 0 passages above 0.20 threshold
- Response: "Insufficient evidence..." (correct — the Attention paper has nothing about Apollo 11)

---

### Stage 16 — Final Response

**What enters:** Formatted text with passage citations
**What leaves:** JSON response body with the assistant reply appended to conversation

**Current state (Week 3):** The retrieved passages ARE the answer. The system does not synthesise them into a fluent paragraph — it presents them as direct quotes with citations.

**Future (Week 4):** An LLM (e.g., Gemini) will read the retrieved passages and generate a fluent, synthesised answer. The passages will serve as context, not the answer itself.

---

## RAG Pipeline Summary

```
                    "Attention Is All You Need.pdf"
                           ↓
               [Stage 1: Upload & Ingest]
                    uploads/7b667107-....pdf
                           ↓
               [Stage 2: Text Extraction]
                    15 pages of text extracted
                           ↓
              [Stage 3-4: Preprocessing & Chunking]
                    62 chunks (avg 140 words each)
                           ↓
               [Stage 6: Embedding (all-MiniLM-L6-v2)]
                    62 × 384-dim vectors
                           ↓
                [Stage 8: Store in ChromaDB]
                    "uploaded_documents" collection
                    
════════════════════════════════════════════════
   AT QUERY TIME (when user asks a question):
════════════════════════════════════════════════

User: "What is multi-head attention?"
                           ↓
              [Stage 10: Embed the question]
                    384-dim question vector
                           ↓
              [Stage 11: Cosine similarity search]
                    Top 5 chunks by distance
                           ↓
              [Stage 12: Threshold filter ≥ 0.20]
                    Keep only relevant chunks
                           ↓
              [Stage 14: Format with citations]
                    Page 5 — 3.2.2 Multi-Head Attention — Score: 0.617
                           ↓
              [Stage 16: Return to frontend]
                    Displayed in chat panel
```
