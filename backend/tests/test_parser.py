import fitz
import pytest
from backend.app.adapters.pymupdf_parser import PyMuPDFParser, clean_watermarks, extract_text_from_ocr_result

def test_clean_watermarks():
    sample = (
        "This is research content.\n"
        "Authorized licensed use limited to: Tezpur University. "
        "Downloaded on September 24,2026 at 15:04:12 UTC from IEEE Xplore. Restrictions apply.\n"
        "More research findings."
    )
    cleaned = clean_watermarks(sample)
    assert "Tezpur University" not in cleaned
    assert "IEEE Xplore" not in cleaned
    assert "This is research content." in cleaned
    assert "More research findings." in cleaned

def test_extract_text_from_ocr_result():
    mock_list = [[None, "Line 1", 0.99], [None, "Line 2", 0.95]]
    text = extract_text_from_ocr_result(mock_list)
    assert "Line 1" in text
    assert "Line 2" in text

def test_pymupdf_parser_init():
    parser = PyMuPDFParser(enable_ocr=True, min_chars_per_page=50)
    assert parser.enable_ocr is True
    assert parser.min_chars_per_page == 50

def test_pymupdf_parser_ocr_fallback(tmp_path):
    # Create a synthetic PDF with an image containing text but no digital font text
    doc = fitz.open()
    page = doc.new_page(width=300, height=150)
    # Add a watermark banner
    page.insert_text((10, 140), "Authorized licensed use limited to: Test. Restrictions apply.")
    test_pdf_path = tmp_path / "test_doc.pdf"
    doc.save(str(test_pdf_path))
    doc.close()

    parser = PyMuPDFParser(enable_ocr=True, min_chars_per_page=100)
    # Empty page after watermark cleaning should fail when no OCR text is detected
    with pytest.raises(ValueError, match="No extractable text found"):
        parser.parse(str(test_pdf_path))
