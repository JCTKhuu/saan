import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from saan.models import Document, DocumentKind, DocumentStatus, Policy
from saan.repos.base import TenantRepository


class DocumentRepository(TenantRepository[Document]):
    def __init__(self, session: AsyncSession, account_id: uuid.UUID) -> None:
        super().__init__(session, Document, account_id)

    async def get_by_sha256(self, sha256: str) -> Document | None:
        result: Document | None = await self.session.scalar(
            self.select_all().where(Document.sha256 == sha256)
        )
        return result

    async def create(
        self,
        *,
        filename: str,
        size_bytes: int,
        sha256: str,
        kind: DocumentKind = DocumentKind.pdf,
        content_type: str = "application/pdf",
        parent_id: uuid.UUID | None = None,
        body_text: str | None = None,
    ) -> Document:
        doc = Document(
            account_id=self.account_id,
            kind=kind,
            parent_id=parent_id,
            filename=filename,
            content_type=content_type,
            size_bytes=size_bytes,
            sha256=sha256,
            # PDFs preview as themselves; images get theirs from the worker.
            preview_sha256=sha256 if kind == DocumentKind.pdf else None,
            body_text=body_text,
            status=DocumentStatus.uploaded,
        )
        self.session.add(doc)
        await self.session.flush()
        return doc

    async def children(self, parent_id: uuid.UUID) -> list[Document]:
        result = await self.session.scalars(
            self.select_all().where(Document.parent_id == parent_id).order_by(Document.id)
        )
        return list(result.all())

    async def policy_id_for(self, document_id: uuid.UUID) -> uuid.UUID | None:
        stmt: Any = select(Policy.id).where(
            Policy.account_id == self.account_id,
            Policy.document_id == document_id,
            Policy.deleted_at.is_(None),
        )
        result: uuid.UUID | None = await self.session.scalar(stmt.limit(1))
        return result

    async def needs_reprocess(self, doc: Document) -> bool:
        """Failed or still 'uploaded' (enqueue lost), or parsed but its policy was deleted."""
        if doc.status in (DocumentStatus.failed, DocumentStatus.uploaded):
            return True
        return doc.status == DocumentStatus.parsed and await self.policy_id_for(doc.id) is None

    def reset(self, doc: Document) -> None:
        doc.status = DocumentStatus.uploaded
        doc.error = None

    async def commit(self) -> None:
        await self.session.commit()

    async def rollback(self) -> None:
        await self.session.rollback()
