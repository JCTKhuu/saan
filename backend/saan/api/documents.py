import hashlib
import uuid
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Response, UploadFile
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError

from saan.api.deps import (
    Enqueue,
    get_documents_repo,
    get_enqueue,
    get_settings_dep,
    get_store,
)
from saan.api.schemas import ChildOut, DocumentOut, UploadResult
from saan.config import Settings
from saan.extract.sniff import detect_kind
from saan.files import clean_filename, content_type_for
from saan.models import Document, DocumentKind
from saan.repos import DocumentRepository
from saan.storage import BlobStore

router = APIRouter(prefix="/documents", tags=["documents"])

MAX_FILES = 10

Repo = Annotated[DocumentRepository, Depends(get_documents_repo)]


SNIFF_BYTES = 4096
_KIND_MAP = {
    "pdf": DocumentKind.pdf,
    "image": DocumentKind.image,
    "eml": DocumentKind.email,
    "msg": DocumentKind.email,
}


async def read_upload(file: UploadFile, max_bytes: int) -> tuple[DocumentKind, str, bytes]:
    """Read an upload: sniff its kind (415) and enforce the size limit (413)."""
    name = clean_filename(file.filename)
    head = await file.read(SNIFF_BYTES)
    sniffed = detect_kind(head, name, file.content_type)
    if sniffed is None:
        raise HTTPException(415, f"{name}: unsupported file type")
    data = head + await file.read(max_bytes - len(head) + 1)
    if len(data) > max_bytes:
        raise HTTPException(413, f"{name}: exceeds {max_bytes // (1024 * 1024)} MB limit")
    return _KIND_MAP[sniffed], content_type_for(sniffed, head), data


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
    payloads = [(clean_filename(f.filename), *await read_upload(f, max_bytes)) for f in files]

    results: list[UploadResult] = []
    to_enqueue: list[uuid.UUID] = []
    # Plain values only: ORM objects expire after a rollback.
    seen: dict[str, UploadResult] = {}
    for filename, kind, content_type, data in payloads:
        digest = hashlib.sha256(data).hexdigest()
        if digest in seen:
            results.append(seen[digest].model_copy(update={"duplicate": True}))
            continue
        existing = await repo.get_by_sha256(digest)
        if existing is None:
            store.put(data)
            try:
                doc = await repo.create(
                    filename=filename,
                    size_bytes=len(data),
                    sha256=digest,
                    kind=kind,
                    content_type=content_type,
                )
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
                    id=doc.id,
                    filename=doc.filename,
                    kind=doc.kind,
                    status=doc.status,
                    duplicate=False,
                )
                seen[digest] = res
                results.append(res)
                continue
        if await repo.needs_reprocess(existing):
            repo.reset(existing)
            await repo.commit()
            to_enqueue.append(existing.id)
        res = UploadResult(
            id=existing.id,
            filename=existing.filename,
            kind=existing.kind,
            status=existing.status,
            duplicate=True,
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
    children: list[ChildOut] = []
    if doc.kind == DocumentKind.email:
        info = doc.split_info or {}
        for child in await repo.children(doc.id):
            children.append(await _child_out(repo, child, duplicate=False))
        for dup in info.get("duplicates", []):
            existing = await repo.get(uuid.UUID(dup["id"]))
            if existing is not None:
                children.append(await _child_out(repo, existing, duplicate=True))
    return DocumentOut(
        id=doc.id,
        filename=doc.filename,
        kind=doc.kind,
        parent_id=doc.parent_id,
        has_preview=doc.preview_sha256 is not None,
        children=children,
        skipped_attachments=doc.skipped_attachments,
        status=doc.status,
        error=doc.error,
        page_count=doc.page_count,
        policy_id=await repo.policy_id_for(doc.id),
        created_at=doc.created_at,
    )


async def _child_out(repo: DocumentRepository, child: Document, *, duplicate: bool) -> ChildOut:
    return ChildOut(
        id=child.id,
        filename=child.filename,
        kind=child.kind,
        status=child.status,
        policy_id=await repo.policy_id_for(child.id),
        duplicate=duplicate,
    )


_SAFE_HEADERS = {"X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store"}


@router.get("/{document_id}/preview")
async def preview_document(
    document_id: uuid.UUID, repo: Repo, store: Annotated[BlobStore, Depends(get_store)]
) -> Response:
    doc = await _get_or_404(repo, document_id)
    if doc.preview_sha256 is None:
        raise HTTPException(404, "No preview")
    try:
        data = store.get(doc.preview_sha256)
    except FileNotFoundError:
        raise HTTPException(404, "No preview") from None
    return Response(
        data,
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="preview.pdf"', **_SAFE_HEADERS},
    )


@router.get("/{document_id}/text")
async def document_text(document_id: uuid.UUID, repo: Repo) -> JSONResponse:
    doc = await _get_or_404(repo, document_id)
    if doc.kind != DocumentKind.email_body or doc.body_text is None:
        raise HTTPException(404, "No text")
    return JSONResponse({"text": doc.body_text}, headers=_SAFE_HEADERS)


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
            **_SAFE_HEADERS,
        },
    )
