import logging
import re
from typing import Callable, List, Optional
import fitz  # PyMuPDF

from ..config import settings
from ..interfaces.contracts import DocumentParser
from ..interfaces.models import Page
from ..interfaces.exceptions import JobCancelledException

logger = logging.getLogger(__name__)

# Watermark / disclaimer patterns that should not count as real document content
WATERMARK_PATTERNS = [
    re.compile(r"Authorized licensed use limited to:.*?Restrictions apply\.", re.DOTALL | re.IGNORECASE),
    re.compile(r"Downloaded on .*? from IEEE Xplore\.", re.IGNORECASE),
]


def clean_watermarks(text: str) -> str:
    """Removes common distributor/publisher watermark banners from text."""
    cleaned = text
    for pattern in WATERMARK_PATTERNS:
        cleaned = pattern.sub("", cleaned)
    return cleaned.strip()


def extract_text_from_ocr_result(res) -> str:
    """Extracts plain or markdown text from RapidOCR output across library versions."""
    if res is None:
        return ""
    if hasattr(res, "to_markdown") and callable(res.to_markdown):
        try:
            return res.to_markdown()
        except Exception:
            pass
    if hasattr(res, "txts") and res.txts:
        return "\n".join(res.txts)
    if isinstance(res, tuple) and len(res) >= 1 and isinstance(res[0], (list, tuple)):
        lines = [item[1] for item in res[0] if len(item) > 1 and item[1]]
        return "\n".join(lines)
    if isinstance(res, list):
        lines = []
        for item in res:
            if isinstance(item, (list, tuple)) and len(item) > 1 and isinstance(item[1], str):
                lines.append(item[1])
            elif isinstance(item, str):
                lines.append(item)
        return "\n".join(lines)
    return str(res)


class PyMuPDFParser(DocumentParser):
    """PDF parser implementation using PyMuPDF with local RapidOCR fallback."""

    def __init__(
        self,
        enable_ocr: Optional[bool] = None,
        min_chars_per_page: Optional[int] = None,
        ocr_dpi: Optional[int] = None,
    ):
        self.enable_ocr = enable_ocr if enable_ocr is not None else settings.ENABLE_OCR
        self.min_chars_per_page = (
            min_chars_per_page if min_chars_per_page is not None else settings.OCR_MIN_CHARS_PER_PAGE
        )
        self.ocr_dpi = ocr_dpi if ocr_dpi is not None else settings.OCR_DPI
        self._ocr_engine = None

    def _get_ocr_engine(self):
        if self._ocr_engine is None and self.enable_ocr:
            try:
                from rapidocr import RapidOCR
                self._ocr_engine = RapidOCR()
            except Exception as e:
                logger.warning(f"Could not initialize RapidOCR: {e}. OCR disabled.")
                self.enable_ocr = False
        return self._ocr_engine

    def parse(
        self,
        path: str,
        on_progress: Optional[Callable[[int, int, str], None]] = None,
        is_cancelled: Optional[Callable[[], bool]] = None,
        **kwargs,
    ) -> List[Page]:
        doc = fitz.open(path)
        pages: List[Page] = []
        has_text = False
        ocr_pages_count = 0
        total_pages = len(doc)

        try:
            for page_idx in range(total_pages):
                if is_cancelled and is_cancelled():
                    raise JobCancelledException(f"Parsing cancelled by user at page {page_idx + 1}/{total_pages}")

                page = doc[page_idx]
                raw_text = page.get_text("text").strip()
                cleaned_text = clean_watermarks(raw_text)

                used_ocr = False
                # If page has very little or no digital text (e.g. scanned, outlined fonts, or only watermark)
                if len(cleaned_text) < self.min_chars_per_page and self.enable_ocr:
                    if is_cancelled and is_cancelled():
                        raise JobCancelledException(f"Parsing cancelled before OCR on page {page_idx + 1}/{total_pages}")
                    if on_progress:
                        on_progress(page_idx + 1, total_pages, f"ocr page {page_idx + 1}/{total_pages}")
                    ocr_engine = self._get_ocr_engine()
                    if ocr_engine:
                        try:
                            pix = page.get_pixmap(dpi=self.ocr_dpi)
                            res = ocr_engine(pix.tobytes("png"))
                            ocr_text = extract_text_from_ocr_result(res).strip()
                            cleaned_ocr = clean_watermarks(ocr_text)
                            if len(cleaned_ocr) > len(cleaned_text):
                                cleaned_text = cleaned_ocr
                                used_ocr = True
                                ocr_pages_count += 1
                        except Exception as e:
                            logger.warning(f"OCR failed on page {page_idx + 1}: {e}")
                else:
                    if on_progress:
                        on_progress(page_idx + 1, total_pages, f"parsing page {page_idx + 1}/{total_pages}")

                if cleaned_text:
                    has_text = True

                pages.append(
                    Page(
                        number=page_idx + 1,
                        text=cleaned_text,
                        metadata={
                            "page_number": page_idx + 1,
                            "ocr_applied": used_ocr,
                        },
                    )
                )
        finally:
            doc.close()

        if not has_text and len(pages) > 0:
            raise ValueError(
                "No extractable text found in this PDF. The document may be scanned or image-only, "
                "and OCR could not detect any readable text."
            )

        if ocr_pages_count > 0:
            logger.info(f"Parsed {len(pages)} pages with OCR applied on {ocr_pages_count} pages.")

        return pages
