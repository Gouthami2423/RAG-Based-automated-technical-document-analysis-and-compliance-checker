"""
=============================================================
  FILE UTILITIES  —  backend/utils/file_utils.py
=============================================================

📚 WHAT IS A UUID?
   UUID = Universally Unique IDentifier.
   A 128-bit random number displayed as 32 hex characters:
     "550e8400-e29b-41d4-a716-446655440000"
   
   uuid4() is completely random. The probability of two collisions
   is so astronomically small it is practically impossible.
   
   We assign one UUID to each uploaded document so:
     • Files get a unique, safe storage name
     • We can reference a document by ID in URLs: /documents/{id}
     • No two documents ever clash, even with the same filename

📚 WHY SANITIZE FILENAMES?
   Users might upload files with dangerous names:
     "../../etc/passwd.pdf"           ← path traversal attack
     "My Research Paper (2024).pdf"   ← spaces break some systems
     "<script>alert(1)</script>.pdf"  ← XSS attempt
   
   Sanitization strips everything except safe characters.

📚 VIVA QUESTION: "What is a path traversal attack?"
   An attacker uploads a file named "../../evil.pdf" hoping the
   server will save it two directories above the intended folder.
   We prevent this by extracting only the filename component
   (Path(name).name) and removing dangerous characters.
=============================================================
"""

import uuid
import re
from pathlib import Path


def generate_document_id() -> str:
    """
    Generate a cryptographically random unique document ID (UUID4).

    Returns:
        str: UUID string, e.g. "a3f2c1d0-8b4e-4a1f-9c3d-2e5f8a7b6c9d"

    Example:
        >>> generate_document_id()
        'f47ac10b-58cc-4372-a567-0e02b2c3d479'
    """
    return str(uuid.uuid4())


def is_valid_pdf(filename: str) -> bool:
    """
    Check whether a filename ends with .pdf (case-insensitive).

    Note: This checks the extension only. PyMuPDF will validate
    the actual binary content when it tries to open the file.

    Args:
        filename: Original filename provided by the user

    Returns:
        True if the file extension is .pdf
    """
    return Path(filename).suffix.lower() == ".pdf"


def sanitize_filename(filename: str) -> str:
    """
    Strip dangerous and problematic characters from a filename.

    Rules:
      - Extract only the basename (removes path traversal)
      - Replace spaces with underscores
      - Keep only: letters, digits, underscore, hyphen, dot
      - Strip leading dots (hidden files on Unix)
      - Fallback to "document.pdf" if name becomes empty

    Args:
        filename: Raw filename from the upload

    Returns:
        Safe filename string

    Examples:
        "My Paper (2024).pdf"  → "My_Paper_2024.pdf"
        "../../evil.pdf"       → "evil.pdf"
        "  .pdf"               → "document.pdf"
    """
    name = Path(filename).name           # strip any directory components
    name = name.replace(" ", "_")        # spaces → underscores
    name = re.sub(r"[^a-zA-Z0-9_\-.]", "", name)   # remove unsafe chars
    name = name.lstrip(".")              # remove leading dots
    if not name or name in {".pdf", "_"}:
        name = "document.pdf"
    return name


def get_stored_filename(doc_id: str, original_filename: str) -> str:
    """
    Build the final filename used to store the PDF on disk.

    Format: {uuid}_{sanitized_original_name}
    Example: "a3f2c1d0-..._My_Research_Paper.pdf"

    Args:
        doc_id:            UUID assigned to this document
        original_filename: User's original filename

    Returns:
        Safe, unique filename for disk storage
    """
    safe_name = sanitize_filename(original_filename)
    return f"{doc_id}_{safe_name}"


def format_file_size(size_bytes: int) -> str:
    """
    Convert a byte count to a human-readable string.

    Args:
        size_bytes: File size in bytes

    Returns:
        Readable string like "2.4 MB" or "512 KB"
    """
    if size_bytes < 1_024:
        return f"{size_bytes} B"
    elif size_bytes < 1_024 ** 2:
        return f"{size_bytes / 1_024:.1f} KB"
    elif size_bytes < 1_024 ** 3:
        return f"{size_bytes / 1_024**2:.1f} MB"
    return f"{size_bytes / 1_024**3:.1f} GB"
