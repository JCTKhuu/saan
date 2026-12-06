"""DB integration tests; skipped unless SAAN_TEST_DATABASE_URL is set."""

import asyncio
import contextlib
import os
import subprocess
import sys
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from sqlalchemy.pool import NullPool

from saan.auth.deps import get_current_account_id
from saan.config import Settings
from saan.db import make_session_factory
from saan.extract.base import ExtractedField, ExtractionResult
from saan.extract.pipeline import PipelineResult
from saan.jobs import tasks
from saan.main import create_app
from saan.models import Account
from saan.storage import LocalDiskStore

DB_URL = os.environ.get("SAAN_TEST_DATABASE_URL")
_URL = make_url(DB_URL) if DB_URL else None
_DB_NAME = (_URL.database or "") if _URL else ""
pytestmark = pytest.mark.skipif(
    _URL is None or not _DB_NAME.endswith("_test") or {"database", "dbname"} & set(_URL.query),
    reason="SAAN_TEST_DATABASE_URL unset, not named '*_test', or overrides the DB via query",
)
BACKEND = Path(__file__).resolve().parent.parent


def alembic(*args: str) -> None:
    """Run alembic against the test DB (never the app's configured one)."""
    assert DB_URL
    env = {**os.environ, "SAAN_DATABASE_URL": DB_URL}
    subprocess.run([sys.executable, "-m", "alembic", *args], cwd=BACKEND, env=env, check=True)


PDF = b"%PDF-1.7\nfake body"
FIELDS = [
    ("provider", "Acme", 0.9),
    ("policy_number", "AB-1", 0.8),
    ("premium_pence", "4550", 0.9),
    ("frequency", "monthly", 0.9),
    ("start_date", "2026-02-01", 0.9),
    ("renewal_date", "2027-02-01", 0.9),
    ("type", "car", 0.7),
]


@dataclass
class Env:
    client: httpx.AsyncClient
    account: dict[str, uuid.UUID]
    other_account: uuid.UUID
    fail: dict[str, bool]


async def _reset_schema(engine: AsyncEngine) -> None:
    async with engine.begin() as conn:
        current = await conn.scalar(text("SELECT current_database()"))
        if not str(current).endswith("_test"):
            pytest.fail(f"refusing to reset non-test database {current!r}")
        await conn.execute(text("DROP SCHEMA public CASCADE"))
        await conn.execute(text("CREATE SCHEMA public"))


@pytest.fixture
async def env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[Env]:
    assert DB_URL
    engine = create_async_engine(DB_URL, poolclass=NullPool)
    await _reset_schema(engine)
    await asyncio.to_thread(alembic, "upgrade", "head")
    factory = make_session_factory(engine)
    async with factory() as s:
        a, b = Account(name="A"), Account(name="B")
        s.add_all([a, b])
        await s.commit()

    fail = {"on": False}

    def fake_extract(_path: Path) -> PipelineResult:
        if fail["on"]:
            raise ValueError("boom")
        res = ExtractionResult("rules", "1", [ExtractedField(n, v, c) for n, v, c in FIELDS])
        return PipelineResult(res, page_count=2, text_chars=900, used_ocr=False)

    monkeypatch.setattr(tasks, "extract_pdf", fake_extract)
    store = LocalDiskStore(tmp_path)
    app = create_app(Settings(database_url=DB_URL))
    account = {"id": a.id}

    async def enqueue(doc_id: uuid.UUID) -> None:
        # The real task re-raises unexpected errors for Procrastinate to retry.
        with contextlib.suppress(Exception):
            await tasks.run_parse(doc_id, factory, store, enqueue)

    app.state.session_factory = factory
    app.state.store = store
    app.state.enqueue = enqueue
    app.dependency_overrides[get_current_account_id] = lambda: account["id"]
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        yield Env(c, account, b.id, fail)
    await _reset_schema(engine)
    await engine.dispose()


async def _upload(c: httpx.AsyncClient, data: bytes = PDF) -> dict[str, Any]:
    r = await c.post("/api/documents", files=[("files", ("p.pdf", data, "application/pdf"))])
    assert r.status_code == 201, r.text
    item: dict[str, Any] = r.json()[0]
    return item


async def test_upload_job_policy_flow(env: Env) -> None:
    doc = await _upload(env.client)
    d = (await env.client.get(f"/api/documents/{doc['id']}")).json()
    assert d["status"] == "parsed"
    assert d["pageCount"] == 2
    assert d["policyId"]
    p = (await env.client.get(f"/api/policies/{d['policyId']}")).json()
    assert p["provider"] == "Acme"
    assert p["premiumPence"] == 4550
    assert p["frequency"] == "monthly"
    assert p["startDate"] == "2026-02-01"
    assert p["status"] == "draft"
    assert p["documentId"] == doc["id"]
    assert p["confidence"]["policyNumber"] == pytest.approx(0.8)
    assert len((await env.client.get("/api/policies")).json()) == 1


async def test_dedupe_per_account(env: Env) -> None:
    first = await _upload(env.client)
    again = await _upload(env.client)
    assert again["duplicate"] is True
    assert again["id"] == first["id"]
    env.account["id"] = env.other_account
    other = await _upload(env.client)
    assert other["duplicate"] is False
    assert other["id"] != first["id"]


async def test_parse_failure_marks_failed(env: Env) -> None:
    env.fail["on"] = True
    doc = await _upload(env.client)
    d = (await env.client.get(f"/api/documents/{doc['id']}")).json()
    assert d["status"] == "failed"
    assert d["error"] == "Processing failed"
    assert d["policyId"] is None


async def test_cross_account_404(env: Env) -> None:
    doc = await _upload(env.client)
    pid = (await env.client.get(f"/api/documents/{doc['id']}")).json()["policyId"]
    env.account["id"] = env.other_account
    c = env.client
    assert (await c.get(f"/api/documents/{doc['id']}")).status_code == 404
    assert (await c.get(f"/api/documents/{doc['id']}/file")).status_code == 404
    assert (await c.get(f"/api/policies/{pid}")).status_code == 404
    assert (await c.patch(f"/api/policies/{pid}", json={"provider": "x"})).status_code == 404
    assert (await c.post(f"/api/policies/{pid}/confirm")).status_code == 404
    assert (await c.delete(f"/api/policies/{pid}")).status_code == 404
    assert (await c.get("/api/policies")).json() == []


async def test_confirm_validation_and_corrections(env: Env) -> None:
    doc = await _upload(env.client)
    pid = (await env.client.get(f"/api/documents/{doc['id']}")).json()["policyId"]
    r = await env.client.patch(f"/api/policies/{pid}", json={"provider": "  "})
    assert r.status_code == 200
    r = await env.client.post(f"/api/policies/{pid}/confirm")
    assert r.status_code == 422
    assert r.json()["detail"][0]["loc"] == ["body", "provider"]
    r = await env.client.patch(
        f"/api/policies/{pid}", json={"provider": "Acme Ltd", "renewalDate": "2025-01-01"}
    )
    r = await env.client.post(f"/api/policies/{pid}/confirm")
    assert r.status_code == 422
    assert r.json()["detail"][0]["loc"] == ["body", "renewalDate"]
    await env.client.patch(f"/api/policies/{pid}", json={"renewalDate": "2027-02-01"})
    r = await env.client.post(f"/api/policies/{pid}/confirm")
    assert r.status_code == 200
    assert r.json()["status"] == "active"

    from sqlalchemy import select

    from saan.models import FieldCorrection

    async with env.client._transport.app.state.session_factory() as s:  # type: ignore[attr-defined]
        rows = (await s.scalars(select(FieldCorrection))).all()
    assert [(x.field, x.extracted_value, x.corrected_value) for x in rows] == [
        ("provider", "Acme", "Acme Ltd")
    ]
    assert rows[0].extractor_version == "1"


async def test_soft_delete(env: Env) -> None:
    doc = await _upload(env.client)
    pid = (await env.client.get(f"/api/documents/{doc['id']}")).json()["policyId"]
    assert (await env.client.delete(f"/api/policies/{pid}")).status_code == 204
    assert (await env.client.get(f"/api/policies/{pid}")).status_code == 404
    assert (await env.client.get("/api/policies")).json() == []
    assert (await env.client.delete(f"/api/policies/{pid}")).status_code == 404
    d = (await env.client.get(f"/api/documents/{doc['id']}")).json()
    assert d["policyId"] is None


async def test_reupload_after_failure_reparses(env: Env) -> None:
    env.fail["on"] = True
    doc = await _upload(env.client)
    env.fail["on"] = False
    again = await _upload(env.client)
    assert again["duplicate"] is True
    assert again["id"] == doc["id"]
    d = (await env.client.get(f"/api/documents/{doc['id']}")).json()
    assert d["status"] == "parsed"
    assert d["policyId"]


async def test_reupload_after_policy_delete_makes_new_draft(env: Env) -> None:
    doc = await _upload(env.client)
    pid = (await env.client.get(f"/api/documents/{doc['id']}")).json()["policyId"]
    await env.client.delete(f"/api/policies/{pid}")
    await _upload(env.client)
    d = (await env.client.get(f"/api/documents/{doc['id']}")).json()
    assert d["status"] == "parsed"
    assert d["policyId"] and d["policyId"] != pid
    # Superseded extraction must not mix into confidence/corrections.
    p = (await env.client.get(f"/api/policies/{d['policyId']}")).json()
    assert p["confidence"]["provider"] == pytest.approx(0.9)


async def test_claim_is_atomic(env: Env) -> None:
    doc = await _upload(env.client)
    factory = env.client._transport.app.state.session_factory  # type: ignore[attr-defined]
    store = env.client._transport.app.state.store  # type: ignore[attr-defined]
    await tasks.run_parse(uuid.UUID(doc["id"]), factory, store)  # parsed: skipped
    assert len((await env.client.get("/api/policies")).json()) == 1


async def test_migration_round_trip(env: Env) -> None:
    # Downgrade to 0002: below that the procrastinate schema can't be reversed.
    await asyncio.to_thread(alembic, "downgrade", "0002")
    await asyncio.to_thread(alembic, "upgrade", "head")


async def test_term_policy_with_end_date_and_missing_premium(env: Env) -> None:
    doc = await _upload(env.client)
    pid = (await env.client.get(f"/api/documents/{doc['id']}")).json()["policyId"]
    r = await env.client.patch(
        f"/api/policies/{pid}",
        json={"premiumPence": None, "renewalDate": None, "endDate": "2046-02-01"},
    )
    assert r.status_code == 200, r.text
    assert r.json()["premiumPence"] is None
    assert r.json()["endDate"] == "2046-02-01"
    r = await env.client.post(f"/api/policies/{pid}/confirm")
    assert r.status_code == 422
    assert [e["loc"] for e in r.json()["detail"]] == [["body", "premiumPence"]]
    await env.client.patch(f"/api/policies/{pid}", json={"premiumPence": 2500})
    assert (await env.client.post(f"/api/policies/{pid}/confirm")).status_code == 200


def _eml_parts(n: int = 2, body: str = "Your premium is £10") -> Any:
    from types import SimpleNamespace

    atts = [
        SimpleNamespace(filename=f"a{i}.pdf", data=b"%PDF-1.7 att" + bytes([i]), kind="pdf")
        for i in range(n)
    ]
    return SimpleNamespace(
        subject="Policy docs",
        sent_at=None,
        sender=None,
        body_text=body,
        attachments=atts,
        skipped=1,
    )


EML = b"From: a@example.test\r\nSubject: Policy\r\nMIME-Version: 1.0\r\n\r\nhi"


async def _upload_eml(c: httpx.AsyncClient) -> dict[str, Any]:
    r = await c.post("/api/documents", files=[("files", ("m.eml", EML, "message/rfc822"))])
    assert r.status_code == 201, r.text
    item: dict[str, Any] = r.json()[0]
    return item


async def test_email_splits_into_children(env: Env, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tasks, "split_email", lambda data, kind, **kw: _eml_parts())
    monkeypatch.setattr(
        tasks,
        "extract_text",
        lambda pages: PipelineResult(
            ExtractionResult("rules", "1", [ExtractedField("provider", "Acme", 0.8, 1, "Acme")]),
            page_count=1,
            text_chars=5,
            used_ocr=False,
        ),
    )
    mail = await _upload_eml(env.client)
    d = (await env.client.get(f"/api/documents/{mail['id']}")).json()
    assert d["kind"] == "email"
    assert d["status"] == "split"
    assert d["skippedAttachments"] == 1
    assert len(d["children"]) == 2  # two attachments; no body draft alongside them
    assert {c["kind"] for c in d["children"]} == {"pdf"}
    assert all(c["status"] == "parsed" and c["policyId"] for c in d["children"])
    assert not any(c["duplicate"] for c in d["children"])
    att = d["children"][0]
    assert (await env.client.get(f"/api/documents/{att['id']}/preview")).status_code == 200
    kid = (await env.client.get(f"/api/documents/{att['id']}")).json()
    assert kid["parentId"] == mail["id"]

    # Another account can't see any of it.
    env.account["id"] = env.other_account
    for doc_id in (mail["id"], att["id"]):
        assert (await env.client.get(f"/api/documents/{doc_id}")).status_code == 404
    assert (await env.client.get(f"/api/documents/{att['id']}/preview")).status_code == 404


async def test_body_only_email_creates_body_draft(
    env: Env, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(tasks, "split_email", lambda data, kind, **kw: _eml_parts(0))
    monkeypatch.setattr(
        tasks,
        "extract_text",
        lambda pages: PipelineResult(
            ExtractionResult("rules", "1", [ExtractedField("provider", "Acme", 0.8, 1, "Acme")]),
            page_count=1,
            text_chars=5,
            used_ocr=False,
        ),
    )
    mail = await _upload_eml(env.client)
    d = (await env.client.get(f"/api/documents/{mail['id']}")).json()
    [body] = d["children"]
    assert body["kind"] == "email_body"
    assert body["status"] == "parsed"
    text = await env.client.get(f"/api/documents/{body['id']}/text")
    assert text.json() == {"text": "Your premium is £10"}
    p = (await env.client.get(f"/api/policies/{body['policyId']}")).json()
    assert p["sources"]["provider"] == {"page": 1, "snippet": "Acme"}
    env.account["id"] = env.other_account
    assert (await env.client.get(f"/api/documents/{body['id']}/text")).status_code == 404


async def test_email_attachment_dedupes_against_existing(
    env: Env, monkeypatch: pytest.MonkeyPatch
) -> None:
    existing = await _upload(env.client, b"%PDF-1.7 att" + bytes([0]))
    monkeypatch.setattr(
        tasks, "split_email", lambda data, kind, **kw: _eml_parts(2, "no signals here")
    )
    mail = await _upload_eml(env.client)
    d = (await env.client.get(f"/api/documents/{mail['id']}")).json()
    assert len(d["children"]) == 2
    dup = next(c for c in d["children"] if c["duplicate"])
    assert dup["id"] == existing["id"]
    assert len(d["children"]) == 2
    assert len((await env.client.get("/api/policies")).json()) == 2


async def test_image_job_stores_converted_preview(
    env: Env, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(tasks, "image_to_pdf", lambda data: b"%PDF-converted")
    jpeg = b"\xff\xd8\xff\xe0" + b"\x00" * 32
    r = await env.client.post("/api/documents", files=[("files", ("p.jpg", jpeg, "image/jpeg"))])
    doc = r.json()[0]
    assert doc["kind"] == "image"
    d = (await env.client.get(f"/api/documents/{doc['id']}")).json()
    assert d["status"] == "parsed"
    assert d["hasPreview"] is True
    prev = await env.client.get(f"/api/documents/{doc['id']}/preview")
    assert prev.content == b"%PDF-converted"


async def test_migration_0005_down_up(env: Env) -> None:
    from sqlalchemy import text as sql

    doc = await _upload(env.client)
    pid = (await env.client.get(f"/api/documents/{doc['id']}")).json()["policyId"]
    await env.client.patch(f"/api/policies/{pid}", json={"type": "income_protection"})
    factory = env.client._transport.app.state.session_factory  # type: ignore[attr-defined]
    async with factory() as s:
        await s.execute(sql("UPDATE document SET status = 'split'"))
        await s.commit()
    await asyncio.to_thread(alembic, "downgrade", "0004")
    async with factory() as s:
        assert (await s.scalar(sql("SELECT type::text FROM policy"))) == "other"
        assert (await s.scalar(sql("SELECT status::text FROM document"))) == "parsed"
    await asyncio.to_thread(alembic, "upgrade", "head")
    async with factory() as s:
        row = (
            await s.execute(sql("SELECT kind::text, sha256 = preview_sha256 FROM document"))
        ).one()
        assert tuple(row) == ("pdf", True)
