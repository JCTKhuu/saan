import tempfile
from dataclasses import dataclass
from pathlib import Path

import pdfplumber
from pdfminer.pdfdocument import PDFPasswordIncorrect

from saan.extract.base import ExtractionResult
from saan.extract.errors import (
    EncryptedPdfError,
    ExtractionError,
    InvalidPdfError,
    PdfTooLongError,
)
from saan.extract.extractors.rules import RulesExtractor

__all__ = [
    "MAX_PAGES",
    "MIN_CHARS_PER_PAGE",
    "EncryptedPdfError",
    "ExtractionError",
    "InvalidPdfError",
    "PdfTooLongError",
    "PipelineResult",
    "extract_pdf",
    "extract_text",
]

MAX_PAGES = 50
MIN_CHARS_PER_PAGE = 50


@dataclass(frozen=True)
class PipelineResult:
    result: ExtractionResult
    page_count: int
    text_chars: int
    used_ocr: bool


def _read_pages(path: Path) -> list[str]:
    try:
        with pdfplumber.open(path) as pdf:
            if len(pdf.pages) > MAX_PAGES:
                raise PdfTooLongError(f"PDF has {len(pdf.pages)} pages (limit {MAX_PAGES})")
            return [page.extract_text() or "" for page in pdf.pages]
    except ExtractionError:
        raise
    except Exception as exc:
        cause = exc.args[0] if exc.args else None
        if isinstance(exc, PDFPasswordIncorrect) or isinstance(cause, PDFPasswordIncorrect):
            raise EncryptedPdfError("PDF is password protected") from exc
        raise InvalidPdfError(f"Unreadable PDF: {exc}") from exc


def _ocr_pdf(src: Path, dst: Path) -> None:
    """Add a text layer to scanned pages. Separate function so tests can stub it."""
    import ocrmypdf

    ocrmypdf.ocr(src, dst, skip_text=True, language="eng", progress_bar=False)


def extract_pdf(path: Path) -> PipelineResult:
    pages = _read_pages(path)
    page_count = len(pages)
    used_ocr = False
    if page_count == 0:
        raise InvalidPdfError("PDF has no pages")

    if sum(len(p) for p in pages) / page_count < MIN_CHARS_PER_PAGE:
        with tempfile.TemporaryDirectory(prefix="saan-ocr-") as tmp:
            out = Path(tmp) / "ocr.pdf"
            try:
                _ocr_pdf(path, out)
            except ExtractionError:
                raise
            except Exception as exc:
                raise InvalidPdfError(f"OCR failed: {exc}") from exc
            pages = _read_pages(out)
        used_ocr = True

    result = RulesExtractor().extract_pages(pages)
    return PipelineResult(
        result=result,
        page_count=page_count,
        text_chars=sum(len(p) for p in pages),
        used_ocr=used_ocr,
    )


def extract_text(pages: list[str]) -> PipelineResult:
    """Extract from already-available text (e.g. an email body); never OCRs."""
    result = RulesExtractor().extract_pages(pages)
    return PipelineResult(
        result=result,
        page_count=len(pages),
        text_chars=sum(len(p) for p in pages),
        used_ocr=False,
    )
