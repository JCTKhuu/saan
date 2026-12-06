import hashlib
import uuid
from collections.abc import AsyncIterator
from datetime import datetime
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from sqlalchemy.exc import IntegrityError

from saan.api.deps import get_documents_repo, get_enqueue, get_store
from saan.config import Settings
from saan.main import create_app
from saan.models import DocumentStatus

PDF = b"%PDF-1.7\n" + b"x" * 100


class FakeRepo:
    def __init__(self) -> None:
        self.docs: dict[uuid.UUID, Any] = {}
        self.commits = 0
        self.rollbacks = 0
        self.race_once = False

    async def get_by_sha256(self, sha: str) -> Any:
        return next((d for d in self.docs.values() if d.sha256 == sha), None)

    async def create(self, *, filename: str, size_bytes: int, sha256: str) -> Any:
        if self.race_once:
            # Simulate a concurrent identical upload committing first.
            self.race_once = False
            await self._insert(filename, size_bytes, sha256)
            raise IntegrityError("insert", {}, Exception("dup"))
        return await self._insert(filename, size_bytes, sha256)

    async def needs_reprocess(self, doc: Any) -> bool:
        return bool(doc.status == DocumentStatus.failed or getattr(doc, "no_policy", False))

    def reset(self, doc: Any) -> None:
        doc.status = DocumentStatus.uploaded
        doc.error = None

    async def rollback(self) -> None:
        self.rollbacks += 1

    async def _insert(self, filename: str, size_bytes: int, sha256: str) -> Any:
        d = SimpleNamespace(
            id=uuid.uuid7(),
            filename=filename,
            size_bytes=size_bytes,
            sha256=sha256,
            content_type="application/pdf",
            status=DocumentStatus.uploaded,
            error=None,
            page_count=None,
            created_at=datetime.now().astimezone(),
        )
        self.docs[d.id] = d
        return d

    async def get(self, id_: uuid.UUID) -> Any:
        return self.docs.get(id_)

    async def policy_id_for(self, _id: uuid.UUID) -> None:
        return None

    async def commit(self) -> None:
        self.commits += 1


class FakeStore:
    def __init__(self) -> None:
        self.blobs: dict[str, bytes] = {}

    def put(self, data: bytes) -> str:
        d = hashlib.sha256(data).hexdigest()
        self.blobs[d] = data
        return d

    def get(self, digest: str) -> bytes:
        try:
            return self.blobs[digest]
        except KeyError:
            raise FileNotFoundError from None


@pytest.fixture
async def env() -> AsyncIterator[tuple[httpx.AsyncClient, FakeRepo, FakeStore, list[uuid.UUID]]]:
    repo, store, queued = FakeRepo(), FakeStore(), []

    async def enqueue(doc_id: uuid.UUID) -> None:
        queued.append(doc_id)

    app = create_app(Settings(max_upload_mb=1))
    app.dependency_overrides[get_documents_repo] = lambda: repo
    app.dependency_overrides[get_store] = lambda: store
    app.dependency_overrides[get_enqueue] = lambda: enqueue
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        yield c, repo, store, queued


def _files(*items: tuple[str, bytes]) -> list[tuple[str, tuple[str, bytes, str]]]:
    return [("files", (n, d, "application/pdf")) for n, d in items]


async def test_upload_ok_stores_and_enqueues(env: Any) -> None:
    c, repo, store, queued = env
    r = await c.post("/api/documents", files=_files(("a.pdf", PDF)))
    assert r.status_code == 201
    [item] = r.json()
    assert item["filename"] == "a.pdf"
    assert item["status"] == "uploaded"
    assert item["duplicate"] is False
    assert queued == [uuid.UUID(item["id"])]
    assert hashlib.sha256(PDF).hexdigest() in store.blobs
    assert repo.commits == 1


async def test_duplicate_not_reenqueued(env: Any) -> None:
    c, _, _, queued = env
    first = (await c.post("/api/documents", files=_files(("a.pdf", PDF)))).json()[0]
    r = await c.post("/api/documents", files=_files(("b.pdf", PDF)))
    [item] = r.json()
    assert item["duplicate"] is True
    assert item["id"] == first["id"]
    assert len(queued) == 1


async def test_duplicate_within_one_request(env: Any) -> None:
    c, _, _, queued = env
    r = await c.post("/api/documents", files=_files(("a.pdf", PDF), ("b.pdf", PDF)))
    assert [i["duplicate"] for i in r.json()] == [False, True]
    assert len(queued) == 1


async def test_non_pdf_415_and_nothing_stored(env: Any) -> None:
    c, repo, store, queued = env
    r = await c.post(
        "/api/documents", files=_files(("a.pdf", PDF), ("evil.pdf", b"MZ\x90\x00not a pdf"))
    )
    assert r.status_code == 415
    assert not repo.docs
    assert not store.blobs
    assert not queued


async def test_magic_checked_not_extension_or_content_type(env: Any) -> None:
    c, *_ = env
    r = await c.post("/api/documents", files=[("files", ("x.png", PDF, "image/png"))])
    assert r.status_code == 201


async def test_too_large_413(env: Any) -> None:
    c, repo, *_ = env
    big = b"%PDF-" + b"0" * (1024 * 1024)
    r = await c.post("/api/documents", files=_files(("big.pdf", big)))
    assert r.status_code == 413
    assert not repo.docs


async def test_exactly_at_limit_ok(env: Any) -> None:
    c, *_ = env
    data = b"%PDF-" + b"0" * (1024 * 1024 - 5)
    r = await c.post("/api/documents", files=_files(("edge.pdf", data)))
    assert r.status_code == 201


async def test_file_count_limits(env: Any) -> None:
    c, *_ = env
    assert (await c.post("/api/documents")).status_code == 422
    many = [(f"{i}.pdf", PDF + bytes([i])) for i in range(11)]
    assert (await c.post("/api/documents", files=_files(*many))).status_code == 422
    ten = many[:10]
    assert (await c.post("/api/documents", files=_files(*ten))).status_code == 201


async def test_download_headers(env: Any) -> None:
    c, *_ = env
    doc = (await c.post("/api/documents", files=_files(("../../my policy.pdf", PDF)))).json()[0]
    assert doc["filename"] == "my policy.pdf"
    r = await c.get(f"/api/documents/{doc['id']}/file")
    assert r.status_code == 200
    assert r.content == PDF
    assert r.headers["content-disposition"].startswith("attachment;")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["content-type"] == "application/pdf"
    assert r.headers["cache-control"] == "private, no-store"


async def test_get_document_camel_case_and_404(env: Any) -> None:
    c, *_ = env
    doc = (await c.post("/api/documents", files=_files(("a.pdf", PDF)))).json()[0]
    body = (await c.get(f"/api/documents/{doc['id']}")).json()
    assert set(body) == {"id", "filename", "status", "error", "pageCount", "policyId", "createdAt"}
    assert (await c.get(f"/api/documents/{uuid.uuid7()}")).status_code == 404
    assert (await c.get(f"/api/documents/{uuid.uuid7()}/file")).status_code == 404


async def test_reupload_failed_resets_and_reenqueues(env: Any) -> None:
    c, repo, _, queued = env
    first = (await c.post("/api/documents", files=_files(("a.pdf", PDF)))).json()[0]
    doc = repo.docs[uuid.UUID(first["id"])]
    doc.status, doc.error = DocumentStatus.failed, "x"
    r = (await c.post("/api/documents", files=_files(("a.pdf", PDF)))).json()[0]
    assert r["duplicate"] is True
    assert r["status"] == "uploaded"
    assert doc.error is None
    assert queued == [doc.id, doc.id]


async def test_reupload_after_policy_deleted_reenqueues(env: Any) -> None:
    c, repo, _, queued = env
    first = (await c.post("/api/documents", files=_files(("a.pdf", PDF)))).json()[0]
    doc = repo.docs[uuid.UUID(first["id"])]
    doc.status, doc.no_policy = DocumentStatus.parsed, True
    r = (await c.post("/api/documents", files=_files(("a.pdf", PDF)))).json()[0]
    assert r["status"] == "uploaded"
    assert len(queued) == 2


async def test_concurrent_identical_upload_reads_as_duplicate(env: Any) -> None:
    c, repo, _, queued = env
    repo.race_once = True
    r = await c.post("/api/documents", files=_files(("a.pdf", PDF)))
    assert r.status_code == 201
    assert r.json()[0]["duplicate"] is True
    assert repo.rollbacks == 1
    assert queued == []


async def test_storage_enospc_is_507_not_db_error(env: Any) -> None:
    import errno

    c, _, store, queued = env

    def full(_data: bytes) -> str:
        raise OSError(errno.ENOSPC, "No space left on device")

    store.put = full
    r = await c.post("/api/documents", files=_files(("a.pdf", PDF)))
    assert r.status_code == 507
    assert "Database" not in r.text
    assert "No space" not in r.text
    assert not queued


async def test_other_storage_oserror_is_500(env: Any) -> None:
    c, _, store, _ = env

    def bad(_data: bytes) -> str:
        raise PermissionError(13, "denied /secret/path")

    store.put = bad
    r = await c.post("/api/documents", files=_files(("a.pdf", PDF)))
    assert r.status_code == 500
    assert r.json() == {"detail": "Storage error"}
