"""Per-kind job dispatch with extraction mocked and no DB."""

import hashlib
import uuid
from datetime import datetime
from types import SimpleNamespace
from typing import Any

import pytest

from saan.extract.base import ExtractionResult
from saan.extract.errors import EmailTooLargeError, InvalidImageError
from saan.extract.pipeline import PipelineResult
from saan.jobs import tasks
from saan.jobs.mapping import has_policy_signals, user_error_message
from saan.models import DocumentKind, DocumentStatus

PIPED = PipelineResult(
    ExtractionResult("rules", "1", []), page_count=1, text_chars=10, used_ocr=False
)


class Store:
    def __init__(self, blobs: dict[str, bytes]) -> None:
        self.blobs = blobs

    def get(self, d: str) -> bytes:
        return self.blobs[d]

    def put(self, data: bytes) -> str:
        d = hashlib.sha256(data).hexdigest()
        self.blobs[d] = data
        return d


def _doc(kind: DocumentKind, data: bytes = b"data", **kw: Any) -> Any:
    return SimpleNamespace(
        id=uuid.uuid7(),
        account_id=uuid.uuid7(),
        kind=kind,
        sha256=hashlib.sha256(data).hexdigest(),
        preview_sha256=None,
        body_text=kw.get("body_text"),
        split_info=None,
        skipped_attachments=None,
        status=DocumentStatus.processing,
    )


@pytest.fixture
def calls(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    log: list[str] = []

    async def persist(_s: Any, _d: Any, piped: Any) -> None:
        assert piped is PIPED
        log.append("persist")

    monkeypatch.setattr(tasks, "_persist", persist)
    monkeypatch.setattr(tasks, "_extract_pdf_bytes", lambda b: (log.append(f"pdf:{b!r}"), PIPED)[1])
    monkeypatch.setattr(tasks, "image_to_pdf", lambda b: (log.append("img"), b"%PDF-conv")[1])
    monkeypatch.setattr(
        tasks, "extract_text", lambda pages: (log.append(f"text:{pages}"), PIPED)[1]
    )
    return log


async def test_pdf_dispatch(calls: list[str]) -> None:
    doc = _doc(DocumentKind.pdf, b"%PDF-x")
    store = Store({doc.sha256: b"%PDF-x"})
    assert await tasks._process(None, doc, store) == []  # type: ignore[arg-type]
    assert calls == ["pdf:b'%PDF-x'", "persist"]
    assert doc.preview_sha256 == doc.sha256


async def test_image_dispatch_stores_converted_preview(calls: list[str]) -> None:
    doc = _doc(DocumentKind.image, b"jpegbytes")
    store = Store({doc.sha256: b"jpegbytes"})
    await tasks._process(None, doc, store)  # type: ignore[arg-type]
    assert calls == ["img", "pdf:b'%PDF-conv'", "persist"]
    assert store.blobs[doc.preview_sha256] == b"%PDF-conv"
    assert doc.preview_sha256 != doc.sha256


async def test_email_body_dispatch(calls: list[str]) -> None:
    doc = _doc(DocumentKind.email_body, body_text="Premium £10")
    await tasks._process(None, doc, Store({}))  # type: ignore[arg-type]
    assert calls == ["text:['Premium £10']", "persist"]


def _parts(body: str, n_att: int = 2) -> Any:
    atts = [
        SimpleNamespace(filename=f"a{i}.pdf", data=b"%PDF-" + bytes([i]), kind="pdf")
        for i in range(n_att)
    ]
    return SimpleNamespace(
        subject="Your policy", sent_at=datetime.now(), sender="x", body_text=body,
        attachments=atts, skipped=3,
    )  # fmt: skip


async def test_email_dispatch_creates_children(monkeypatch: pytest.MonkeyPatch) -> None:
    doc = _doc(DocumentKind.email, b"From: a\r\n\r\n")
    store = Store({doc.sha256: b"From: a\r\n\r\n"})
    monkeypatch.setattr(tasks, "split_email", lambda data, kind, **kw: _parts("Premium £10/month"))
    made: list[dict[str, Any]] = []
    other = SimpleNamespace(id=uuid.uuid7(), filename="old.pdf", kind=DocumentKind.pdf)

    async def add_child(_s: Any, _p: Any, _st: Any, **kw: Any) -> Any:
        made.append(kw)
        if kw["filename"] == "a1.pdf":
            return other, False, True  # duplicate of an existing document
        return SimpleNamespace(id=uuid.uuid7(), status=DocumentStatus.uploaded), True, False

    monkeypatch.setattr(tasks, "_add_child", add_child)
    ids = await tasks._process(None, doc, store)  # type: ignore[arg-type]
    # Attachments present: no email_body draft even though the body has £ and a keyword.
    assert [m["kind"] for m in made] == [DocumentKind.pdf, DocumentKind.pdf]
    assert len(ids) == 1  # a0 only; the duplicate is not re-enqueued
    assert doc.skipped_attachments == 3
    assert doc.split_info == {
        "duplicates": [{"id": str(other.id), "filename": "old.pdf", "kind": "pdf"}],
    }


async def test_email_without_signals_has_no_body_child(monkeypatch: pytest.MonkeyPatch) -> None:
    doc = _doc(DocumentKind.email, b"x")
    monkeypatch.setattr(tasks, "split_email", lambda d, k, **kw: _parts("See you at lunch", 1))
    made: list[dict[str, Any]] = []

    async def add_child(_s: Any, _p: Any, _st: Any, **kw: Any) -> Any:
        made.append(kw)
        return SimpleNamespace(id=uuid.uuid7(), status=DocumentStatus.uploaded), True, False

    monkeypatch.setattr(tasks, "_add_child", add_child)
    await tasks._process(None, doc, Store({doc.sha256: b"x"}))  # type: ignore[arg-type]
    assert [m["kind"] for m in made] == [DocumentKind.pdf]


async def test_body_child_only_without_attachments(monkeypatch: pytest.MonkeyPatch) -> None:
    doc = _doc(DocumentKind.email, b"x")
    monkeypatch.setattr(
        tasks, "split_email", lambda d, k, **kw: _parts("Your policy premium is £10", 0)
    )
    made: list[dict[str, Any]] = []

    async def add_child(_s: Any, _p: Any, _st: Any, **kw: Any) -> Any:
        made.append(kw)
        return SimpleNamespace(id=uuid.uuid7(), status=DocumentStatus.uploaded), True, False

    monkeypatch.setattr(tasks, "_add_child", add_child)
    ids = await tasks._process(None, doc, Store({doc.sha256: b"x"}))  # type: ignore[arg-type]
    assert [m["kind"] for m in made] == [DocumentKind.email_body]
    assert made[0]["body_text"] == "Your policy premium is £10"
    assert len(ids) == 1


async def test_split_passes_upload_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    from saan.config import get_settings

    doc = _doc(DocumentKind.email, b"x")
    seen: dict[str, Any] = {}

    def split(d: bytes, kind: str, **kw: Any) -> Any:
        seen.update(kw)
        return _parts("nothing", 0)

    monkeypatch.setattr(tasks, "split_email", split)
    await tasks._process(None, doc, Store({doc.sha256: b"x"}))  # type: ignore[arg-type]
    assert seen == {"max_attachment_bytes": get_settings().max_upload_mb * 1024 * 1024}


async def test_msg_magic_selects_msg_splitter(monkeypatch: pytest.MonkeyPatch) -> None:
    data = tasks.OLE_MAGIC + b"\x00" * 8
    doc = _doc(DocumentKind.email, data)
    seen: list[str] = []

    def split(d: bytes, kind: str, **kw: Any) -> Any:
        seen.append(kind)
        return _parts("nothing", 0)

    monkeypatch.setattr(tasks, "split_email", split)
    await tasks._process(None, doc, Store({doc.sha256: data}))  # type: ignore[arg-type]
    assert seen == ["msg"]


@pytest.mark.parametrize(
    ("text", "expected"),
    [("Your premium is £12.50", True), ("Policy cover costs £ 5", True),
     ("Your policy renews", False), ("£ 5 for lunch", False), ("lunch at noon", False),
     ("recovery £5", False)],
)  # fmt: skip
def test_policy_signals(text: str, expected: bool) -> None:
    assert has_policy_signals(text) is expected


def test_new_error_messages_are_fixed_text() -> None:
    assert "image" in user_error_message(InvalidImageError("/secret"))
    assert "attachments" in user_error_message(EmailTooLargeError("x"))
