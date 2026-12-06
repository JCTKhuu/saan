import hashlib
import uuid
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Response, UploadFile
from sqlalchemy.exc import IntegrityError

from saan.api.deps import (
    Enqueue,
    get_documents_repo,
    get_enqueue,
    get_settings_dep,
    get_store,
)
from saan.api.schemas import DocumentOut, UploadResult
from saan.config import Settings
from saan.models import Document
from saan.repos import DocumentRepository
from saan.storage import BlobStore

router = APIRouter(prefix="/documents", tags=["documents"])

MAX_FILES = 10
PDF_MAGIC = b"%PDF-"

Repo = Annotated[DocumentRepository, Depends(get_documents_repo)]


def clean_filename(name: str | None) -> str:
    base = (name or "").replace("\\", "/").rsplit("/", 1)[-1]
    base = "".join(c for c in base if c.isprintable()).strip()
    return base[:255] or "document.pdf"


async def read_pdf(file: UploadFile, max_bytes: int) -> bytes:
    """Read an upload, enforcing the PDF magic (415) and size limit (413)."""
    head = await file.read(len(PDF_MAGIC))
    if not head.startswith(PDF_MAGIC):
        raise HTTPException(415, f"{clean_filename(file.filename)}: not a PDF")
    data = head + await file.read(max_bytes - len(head) + 1)
    if len(data) > max_bytes:
        raise HTTPException(
            413, f"{clean_filename(file.filename)}: exceeds {max_bytes // (1024 * 1024)} MB limit"
        )
    return data


@router.post("", status_code=201, response_model=list[UploadResult])
async def upload_documents(
    files: list[UploadFile],
    repo: Repo,
    store: Annotated[BlobStore, Depends(get_store)],
    settings: Annotated[Settings, Depends(get_settings_dep)],
    enqueue: Annotated[Enqueue, Depends(get_enqueue)],
) -> list[UploadResult]:
    if not 1 <= len(files) <= MAX_FILES:
        raise HTTPException(422, f"Upload 1 to {MAX_FILES} files")
    max_bytes = settings.max_upload_mb * 1024 * 1024
    payloads = [(clean_filename(f.filename), await read_pdf(f, max_bytes)) for f in files]

    results: list[UploadResult] = []
    to_enqueue: list[uuid.UUID] = []
    # Plain values only: ORM objects expire after a rollback.
    seen: dict[str, UploadResult] = {}
    for filename, data in payloads:
        digest = hashlib.sha256(data).hexdigest()
        if digest in seen:
            results.append(seen[digest].model_copy(update={"duplicate": True}))
            continue
        existing = await repo.get_by_sha256(digest)
        if existing is None:
            store.put(data)
            try:
                doc = await repo.create(filename=filename, size_bytes=len(data), sha256=digest)
                await repo.commit()
            except IntegrityError:
                # Concurrent identical upload won the race.
                await repo.rollback()
                existing = await repo.get_by_sha256(digest)
                if existing is None:
                    raise
            else:
                to_enqueue.append(doc.id)
                res = UploadResult(
                    id=doc.id, filename=doc.filename, status=doc.status, duplicate=False
                )
                seen[digest] = res
                results.append(res)
                continue
        if await repo.needs_reprocess(existing):
            repo.reset(existing)
            await repo.commit()
            to_enqueue.append(existing.id)
        res = UploadResult(
            id=existing.id, filename=existing.filename, status=existing.status, duplicate=True
        )
        seen[digest] = res
        results.append(res)
    for doc_id in to_enqueue:
        await enqueue(doc_id)
    return results


async def _get_or_404(repo: DocumentRepository, document_id: uuid.UUID) -> Document:
    doc = await repo.get(document_id)
    if doc is None:
        raise HTTPException(404, "Document not found")
    return doc


@router.get("/{document_id}", response_model=DocumentOut)
async def get_document(document_id: uuid.UUID, repo: Repo) -> DocumentOut:
    doc = await _get_or_404(repo, document_id)
    return DocumentOut(
        id=doc.id,
        filename=doc.filename,
        status=doc.status,
        error=doc.error,
        page_count=doc.page_count,
        policy_id=await repo.policy_id_for(doc.id),
        created_at=doc.created_at,
    )


@router.get("/{document_id}/file")
async def download_document(
    document_id: uuid.UUID, repo: Repo, store: Annotated[BlobStore, Depends(get_store)]
) -> Response:
    doc = await _get_or_404(repo, document_id)
    try:
        data = store.get(doc.sha256)
    except FileNotFoundError:
        raise HTTPException(404, "File not found") from None
    ascii_name = doc.filename.encode("ascii", "ignore").decode().replace('"', "") or "document.pdf"
    return Response(
        data,
        media_type=doc.content_type,
        headers={
            "Content-Disposition": (
                f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(doc.filename)}"
            ),
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )
