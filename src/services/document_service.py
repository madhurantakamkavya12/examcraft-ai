import re
from typing import List, Tuple
import fitz  # PyMuPDF
import nltk
from sqlalchemy.orm import Session
from src.config import settings
from src.database.models import Document, Subject

_NLTK_READY = False


def _ensure_nltk() -> None:
    global _NLTK_READY
    if _NLTK_READY:
        return
    for pkg in ("punkt", "punkt_tab", "stopwords"):
        try:
            nltk.data.find(f"tokenizers/{pkg}" if "punkt" in pkg else f"corpora/{pkg}")
        except LookupError:
            try:
                nltk.download(pkg, quiet=True)
            except Exception:
                pass
    _NLTK_READY = True


def clean_text(raw_text: str) -> str:
    text = raw_text.replace("\x00", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def extract_text_from_bytes(
    file_bytes: bytes, filename: str
) -> Tuple[bool, str, str, int]:
    """Extract text from PDF or TXT bytes cleanly with detailed error reporting."""
    max_bytes = settings.max_upload_size_mb * 1024 * 1024
    if len(file_bytes) == 0:
        return False, "", f"'{filename}' is empty (0 bytes).", 0
    if len(file_bytes) > max_bytes:
        return False, "", f"'{filename}' exceeds the {settings.max_upload_size_mb} MB limit.", 0

    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in ("pdf", "txt"):
        return False, "", f"Unsupported file type '.{ext}'. Only PDF and TXT are allowed.", 0

    if ext == "txt":
        for encoding in ("utf-8", "utf-16", "latin-1"):
            try:
                decoded = clean_text(file_bytes.decode(encoding))
                if len(decoded) < 30:
                    return False, "", f"'{filename}' contains insufficient readable text ({len(decoded)} chars).", 1
                return True, decoded, "TXT extracted successfully.", 1
            except UnicodeDecodeError:
                continue
        return False, "", f"Unable to decode '{filename}' as readable text.", 0

    # PDF extraction via PyMuPDF
    try:
        doc = fitz.open(stream=file_bytes, filetype="pdf")
    except Exception as exc:
        return False, "", f"Failed to open PDF '{filename}': {exc}", 0

    if doc.is_encrypted and not doc.authenticate(""):
        doc.close()
        return False, "", f"PDF '{filename}' is password-protected/encrypted.", 0

    page_count = len(doc)
    if page_count == 0:
        doc.close()
        return False, "", f"PDF '{filename}' has 0 pages.", 0

    pages_text: List[str] = []
    for page in doc:
        pages_text.append(page.get_text("text"))
    doc.close()

    combined = clean_text("\n\n".join(pages_text))
    if len(combined) < 50:
        return (
            False,
            "",
            f"PDF '{filename}' appears scanned, image-only, or empty (extracted {len(combined)} chars). "
            "Please upload a text-searchable PDF or TXT file.",
            page_count,
        )
    return True, combined, "PDF extracted successfully.", page_count


def chunk_text(text: str, max_words: int = 220, overlap_words: int = 40) -> List[str]:
    """Split academic text into overlapping sentence-aware chunks."""
    _ensure_nltk()
    try:
        sentences = nltk.tokenize.sent_tokenize(text)
    except Exception:
        sentences = re.split(r"(?<=[.!?])\s+", text)

    chunks: List[str] = []
    current_words: List[str] = []

    for sent in sentences:
        words = sent.split()
        if not words:
            continue
        if len(current_words) + len(words) > max_words and current_words:
            chunks.append(" ".join(current_words))
            current_words = current_words[-overlap_words:] if overlap_words > 0 else []
        current_words.extend(words)

    if current_words:
        chunks.append(" ".join(current_words))

    return chunks if chunks else ([text[:1500]] if text else [])


def get_or_create_subject(
    db: Session, name: str, code: str, description: str, user_id: int
) -> Subject:
    clean_name = name.strip()
    existing = db.query(Subject).filter(Subject.name == clean_name).first()
    if existing:
        return existing
    subject = Subject(
        name=clean_name,
        code=code.strip(),
        description=description.strip(),
        created_by=user_id,
    )
    db.add(subject)
    db.flush()
    return subject


def save_uploaded_document(
    db: Session,
    subject_id: int,
    user_id: int,
    filename: str,
    file_bytes: bytes,
    vector_service=None,
) -> tuple[bool, str, Document | None]:
    ok, extracted_text, msg, page_count = extract_text_from_bytes(file_bytes, filename)
    if not ok:
        return False, msg, None

    chunks = chunk_text(extracted_text)
    ext = filename.rsplit(".", 1)[-1].lower()
    document = Document(
        subject_id=subject_id,
        uploaded_by=user_id,
        filename=filename,
        file_type=ext,
        file_size_bytes=len(file_bytes),
        page_count=page_count,
        raw_text=extracted_text,
        chunk_count=len(chunks),
        status="Processed",
    )
    db.add(document)
    db.flush()

    index_note = ""
    if vector_service is not None:
        try:
            indexed = vector_service.index_document_chunks(
                document_id=document.id,
                subject_id=subject_id,
                filename=filename,
                chunks=chunks,
            )
            if not indexed:
                index_note = " (TF-IDF local retrieval active)"
        except Exception:
            index_note = " (TF-IDF local retrieval active)"

    return True, f"Uploaded '{filename}' ({page_count} pages, {len(chunks)} chunks){index_note}.", document


def delete_document(db: Session, document_id: int, vector_service=None) -> tuple[bool, str]:
    doc = db.query(Document).filter(Document.id == document_id).first()
    if not doc:
        return False, "Document not found."
    fname = doc.filename
    if vector_service is not None:
        try:
            vector_service.delete_document_chunks(document_id)
        except Exception:
            pass
    db.delete(doc)
    db.flush()
    return True, f"Deleted document '{fname}'."