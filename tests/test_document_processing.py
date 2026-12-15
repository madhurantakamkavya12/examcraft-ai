import fitz
from src.services.document_service import chunk_text, extract_text_from_bytes


def test_txt_extraction_and_chunking():
    text = ("Machine learning studies algorithms that improve through experience. " * 40).encode("utf-8")
    ok, extracted, _, pages = extract_text_from_bytes(text, "notes.txt")
    assert ok and pages == 1
    chunks = chunk_text(extracted, max_words=60, overlap_words=10)
    assert len(chunks) >= 3


def test_pdf_extraction_and_empty_rejection():
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Supervised learning uses labeled datasets to train predictive models accurately.")
    pdf_bytes = doc.tobytes()
    doc.close()

    ok, extracted, _, pages = extract_text_from_bytes(pdf_bytes, "syllabus.pdf")
    assert ok and pages == 1 and "Supervised learning" in extracted

    ok_empty, _, msg, _ = extract_text_from_bytes(b"", "empty.pdf")
    assert not ok_empty and "empty" in msg.lower()