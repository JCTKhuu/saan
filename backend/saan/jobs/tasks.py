import asyncio
import hashlib
import logging
import tempfile
import uuid
from collections.abc import Awaitable, Callable
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Any

import procrastinate
from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from saan.config import get_settings
from saan.db import make_engine, make_session_factory
from saan.extract.errors import ExtractionError
from saan.extract.normalise import image_to_pdf, split_email
from saan.extract.pipeline import PipelineResult, extract_pdf, extract_text
from saan.files import clean_filename, content_type_for
from saan.jobs.app import app
from saan.jobs.mapping import draft_policy_values, has_policy_signals, user_error_message
from saan.models import (
    Document,
    DocumentKind,
    DocumentStatus,
    ExtractedField,
    Extraction,
    Policy,
)
from saan.repos import DocumentRepository
from saan.storage import BlobStore, LocalDiskStore

logger = logging.getLogger(__name__)

OLE_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
MAX_BODY_CHARS = 200_000

Enqueue = Callable[[uuid.UUID], Awaitable[None]]


@lru_cache
def _session_factory() -> async_sessionmaker[AsyncSession]:
    return make_session_factory(make_engine())


@lru_cache
def _store() -> BlobStore:
    return LocalDiskStore(get_settings().blob_dir)


async def _defer(document_id: uuid.UUID) -> None:
    await parse_document.defer_async(document_id=str(document_id))


def _extract_pdf_bytes(data: bytes) -> PipelineResult:
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "doc.pdf"
        path.write_bytes(data)
        return extract_pdf(path)


async def _persist(session: AsyncSession, doc: Document, piped: PipelineResult) -> None:
    """Replace any earlier extraction, store fields and add a draft policy."""
    await session.execute(
        update(Extraction)
        .where(Extraction.document_id == doc.id, Extraction.deleted_at.is_(None))
        .values(deleted_at=datetime.now().astimezone())
    )
    extraction = Extraction(
        account_id=doc.account_id,
        document_id=doc.id,
        extractor_name=piped.result.extractor_name,
        extractor_version=piped.result.extractor_version,
        text_chars=piped.text_chars,
        used_ocr=piped.used_ocr,
    )
    session.add(extraction)
    await session.flush()
    session.add_all(
        ExtractedField(
            account_id=doc.account_id,
            extraction_id=extraction.id,
            name=f.name,
            value=f.value,
            confidence=f.confidence,
            page=f.page,
            snippet=f.snippet,
        )
        for f in piped.result.fields
    )
    session.add(
        Policy(account_id=doc.account_id, document_id=doc.id, **draft_policy_values(piped.result))
    )
    doc.page_count = piped.page_count
    doc.status = DocumentStatus.parsed


async def _add_child(
    session: AsyncSession,
    parent: Document,
    store: BlobStore,
    *,
    filename: str,
    kind: DocumentKind,
    content_type: str,
    data: bytes,
    body_text: str | None = None,
) -> tuple[Document, bool, bool]:
    """Create (or find) a child. Returns (doc, is_new_or_ours, is_duplicate_of_other)."""
    repo = DocumentRepository(session, parent.account_id)
    digest = hashlib.sha256(data).hexdigest()
    existing = await repo.get_by_sha256(digest)
    if existing is None:
        if body_text is None:
            store.put(data)
        try:
            async with session.begin_nested():
                child = await repo.create(
                    filename=filename,
                    size_bytes=len(data),
                    sha256=digest,
                    kind=kind,
                    content_type=content_type,
                    parent_id=parent.id,
                    body_text=body_text,
                )
            return child, True, False
        except IntegrityError:
            existing = await repo.get_by_sha256(digest)
            if existing is None:
                raise
    # A child from an earlier (retried) split is ours; anything else is another document.
    return existing, existing.parent_id == parent.id, existing.parent_id != parent.id


async def _split(session: AsyncSession, doc: Document, store: BlobStore) -> list[uuid.UUID]:
    """Split an email into child documents; return ids to enqueue."""
    data = store.get(doc.sha256)
    parts = await asyncio.to_thread(
        split_email,
        data,
        "msg" if data.startswith(OLE_MAGIC) else "eml",
        max_attachment_bytes=get_settings().max_upload_mb * 1024 * 1024,
    )
    to_enqueue: list[uuid.UUID] = []
    duplicates: list[dict[str, str]] = []

    async def add(**kw: Any) -> None:
        child, ours, dup = await _add_child(session, doc, store, **kw)
        if dup:
            duplicates.append(
                {"id": str(child.id), "filename": child.filename, "kind": child.kind.value}
            )
        elif ours and child.status in (DocumentStatus.uploaded, DocumentStatus.failed):
            to_enqueue.append(child.id)

    for att in parts.attachments:
        await add(
            filename=clean_filename(att.filename, "attachment"),
            kind=DocumentKind.pdf if att.kind == "pdf" else DocumentKind.image,
            content_type=content_type_for(att.kind, att.data[:16]),
            data=att.data,
        )
    # The body only becomes a draft when there is no attachment to carry the policy.
    if not parts.attachments and has_policy_signals(parts.body_text):
        body = parts.body_text[:MAX_BODY_CHARS]
        await add(
            filename=clean_filename(parts.subject, "Email body"),
            kind=DocumentKind.email_body,
            content_type="text/plain",
            data=body.encode(),
            body_text=body,
        )
    doc.skipped_attachments = parts.skipped
    doc.split_info = {"duplicates": duplicates}
    return to_enqueue


async def _process(session: AsyncSession, doc: Document, store: BlobStore) -> list[uuid.UUID]:
    """Run the per-kind pipeline; return child ids to enqueue after commit."""
    if doc.kind == DocumentKind.email:
        return await _split(session, doc, store)
    if doc.kind == DocumentKind.email_body:
        piped = await asyncio.to_thread(extract_text, [doc.body_text or ""])
    elif doc.kind == DocumentKind.image:
        pdf = await asyncio.to_thread(image_to_pdf, store.get(doc.sha256))
        doc.preview_sha256 = store.put(pdf)
        piped = await asyncio.to_thread(_extract_pdf_bytes, pdf)
    else:
        doc.preview_sha256 = doc.sha256
        piped = await asyncio.to_thread(_extract_pdf_bytes, store.get(doc.sha256))
    await _persist(session, doc, piped)
    return []


async def run_parse(
    document_id: uuid.UUID,
    factory: async_sessionmaker[AsyncSession],
    store: BlobStore,
    enqueue: Enqueue | None = None,
) -> None:
    """Parse a document. Known extraction errors fail permanently; others re-raise for retry."""
    enqueue = enqueue or _defer
    async with factory() as session:
        claimed = await session.scalar(
            update(Document)
            .where(
                Document.id == document_id,
                Document.deleted_at.is_(None),
                Document.status.in_([DocumentStatus.uploaded, DocumentStatus.failed]),
            )
            .values(status=DocumentStatus.processing, error=None)
            .returning(Document.id)
        )
        await session.commit()
        if claimed is None:
            return
        doc = await session.get(Document, document_id)
        assert doc is not None
        retry: Exception | None = None
        children: list[uuid.UUID] = []
        try:
            children = await _process(session, doc, store)
            await session.commit()
            # Parent becomes "split" only once every child is queued; a failure here
            # leaves it failed (retryable) and the retry re-enqueues the existing children.
            for child_id in children:
                await enqueue(child_id)
            if doc.kind == DocumentKind.email:
                doc.status = DocumentStatus.split_
                await session.commit()
        except Exception as exc:
            logger.exception("parse_document failed", extra={"document_id": str(document_id)})
            await session.rollback()
            doc.status = DocumentStatus.failed
            doc.error = user_error_message(exc)
            await session.commit()
            if not isinstance(exc, ExtractionError):
                retry = exc
        if retry is not None:
            raise retry


# TODO: sweep documents (and email children) stuck in "processing"/"uploaded" after a worker
# crash or lost enqueue back to failed/uploaded and re-enqueue them.
@app.task(
    name="parse_document",
    retry=procrastinate.RetryStrategy(max_attempts=3, exponential_wait=10),
)
async def parse_document(document_id: str) -> None:
    await run_parse(uuid.UUID(document_id), _session_factory(), _store())
