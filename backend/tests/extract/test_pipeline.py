from pathlib import Path

import pytest
from reportlab.pdfgen import canvas

from saan.extract import pipeline
from saan.extract.pipeline import (
    EncryptedPdfError,
    ExtractionError,
    InvalidPdfError,
    PdfTooLongError,
    extract_pdf,
)


def fields(res: pipeline.PipelineResult) -> dict[str, str]:
    return {f.name: f.value for f in res.result.fields}


def test_text_pdf_no_ocr(motor_pdf: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(src: Path, dst: Path) -> None:
        raise AssertionError("OCR should not run")

    monkeypatch.setattr(pipeline, "_ocr_pdf", boom)
    res = extract_pdf(motor_pdf)
    assert not res.used_ocr
    assert res.page_count == 1
    assert res.text_chars > 200
    assert res.result.extractor_name == "rules"
    assert fields(res)["policy_number"] == "QM-7731-20"


def test_ocr_triggered_for_low_text_and_stubbed(
    scanned_pdf: Path, motor_pdf: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[Path] = []

    def fake_ocr(src: Path, dst: Path) -> None:
        calls.append(src)
        dst.write_bytes(motor_pdf.read_bytes())

    monkeypatch.setattr(pipeline, "_ocr_pdf", fake_ocr)
    res = extract_pdf(scanned_pdf)
    assert calls == [scanned_pdf]
    assert res.used_ocr
    assert fields(res)["policy_number"] == "QM-7731-20"


def test_ocr_failure_is_extraction_error(
    scanned_pdf: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(src: Path, dst: Path) -> None:
        raise RuntimeError("tesseract exploded")

    monkeypatch.setattr(pipeline, "_ocr_pdf", fail)
    with pytest.raises(InvalidPdfError):
        extract_pdf(scanned_pdf)


@pytest.mark.ocr
def test_real_ocr(scanned_pdf: Path) -> None:
    res = extract_pdf(scanned_pdf)
    f = fields(res)
    assert res.used_ocr
    assert res.text_chars > 100
    assert f["type"] == "car"
    assert f["policy_number"] == "ZL481516"
    assert f["premium_pence"] == "61240"
    assert f["start_date"] == "2026-04-05"
    assert f["renewal_date"] == "2027-04-05"


def test_encrypted(encrypted_pdf: Path) -> None:
    with pytest.raises(EncryptedPdfError):
        extract_pdf(encrypted_pdf)


def test_not_a_pdf(not_a_pdf: Path, tmp_path: Path) -> None:
    with pytest.raises(InvalidPdfError):
        extract_pdf(not_a_pdf)
    with pytest.raises(InvalidPdfError):
        extract_pdf(tmp_path / "missing.pdf")


def test_too_long(tmp_path: Path) -> None:
    p = tmp_path / "long.pdf"
    c = canvas.Canvas(str(p))
    for i in range(51):
        c.drawString(50, 800, f"Page {i} " + "x" * 80)
        c.showPage()
    c.save()
    with pytest.raises(PdfTooLongError):
        extract_pdf(p)


def test_error_hierarchy() -> None:
    for exc in (EncryptedPdfError, PdfTooLongError, InvalidPdfError):
        assert issubclass(exc, ExtractionError)
