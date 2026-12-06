import asyncio
import logging
import tempfile
import uuid
from datetime import datetime
from functools import lru_cache
from pathlib import Path

import procrastinate
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from saan.config import get_settings
from saan.db import make_engine, make_session_factory
from saan.extract.errors import ExtractionError
from saan.extract.pipeline import PipelineResult, extract_pdf
from saan.jobs.app import app
from saan.jobs.mapping import draft_policy_values, user_error_message
from saan.models import Document, DocumentStatus, ExtractedField, Extraction, Policy
from saan.storage import BlobStore, LocalDiskStore

logger = logging.getLogger(__name__)


@lru_cache
def _session_factory() -> async_sessionmaker[AsyncSession]:
    return make_session_factory(make_engine())


@lru_cache
def _store() -> BlobStore:
    return LocalDiskStore(get_settings().blob_dir)


def _run_pipeline(store: BlobStore, sha256: str) -> PipelineResult:
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "doc.pdf"
        path.write_bytes(store.get(sha256))
        return extract_pdf(path)


async def run_parse(
    document_id: uuid.UUID, factory: async_sessionmaker[AsyncSession], store: BlobStore
) -> None:
    """Parse a document. Known extraction errors fail permanently; others re-raise for retry."""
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
        try:
            piped = await asyncio.to_thread(_run_pipeline, store, doc.sha256)
            # Supersede any extraction from an earlier run.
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
                Policy(
                    account_id=doc.account_id,
                    document_id=doc.id,
                    **draft_policy_values(piped.result),
                )
            )
            doc.page_count = piped.page_count
            doc.status = DocumentStatus.parsed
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


# TODO: sweep documents stuck in "processing" (worker crash) back to failed/uploaded.
@app.task(
    name="parse_document",
    retry=procrastinate.RetryStrategy(max_attempts=3, exponential_wait=10),
)
async def parse_document(document_id: str) -> None:
    await run_parse(uuid.UUID(document_id), _session_factory(), _store())
