import uuid
from datetime import datetime

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from saan.models import ExtractedField, Extraction, FieldCorrection, Policy
from saan.repos.base import TenantRepository


class PolicyRepository(TenantRepository[Policy]):
    def __init__(self, session: AsyncSession, account_id: uuid.UUID) -> None:
        super().__init__(session, Policy, account_id)

    async def list_newest_first(self) -> list[Policy]:
        result = await self.session.scalars(self.select_all().order_by(Policy.created_at.desc()))
        return list(result.all())

    async def field_meta_by_document(
        self, document_ids: list[uuid.UUID]
    ) -> dict[uuid.UUID, dict[str, tuple[float, int | None, str | None]]]:
        """snake_case field -> (confidence, page, snippet), per document."""
        if not document_ids:
            return {}
        rows = await self.session.execute(
            select(
                Extraction.document_id,
                ExtractedField.name,
                ExtractedField.confidence,
                ExtractedField.page,
                ExtractedField.snippet,
            )
            .join(ExtractedField, ExtractedField.extraction_id == Extraction.id)
            .where(
                Extraction.account_id == self.account_id,
                Extraction.document_id.in_(document_ids),
                Extraction.deleted_at.is_(None),
                ExtractedField.deleted_at.is_(None),
            )
        )
        out: dict[uuid.UUID, dict[str, tuple[float, int | None, str | None]]] = {}
        for doc_id, name, conf, page, snippet in rows:
            out.setdefault(doc_id, {})[name] = (conf, page, snippet)
        return out

    async def extracted_values(self, document_id: uuid.UUID) -> tuple[str | None, dict[str, str]]:
        """(extractor_version, name -> raw extracted value) for a document."""
        rows = await self.session.execute(
            select(Extraction.extractor_version, ExtractedField.name, ExtractedField.value)
            .join(ExtractedField, ExtractedField.extraction_id == Extraction.id)
            .where(
                Extraction.account_id == self.account_id,
                Extraction.document_id == document_id,
                Extraction.deleted_at.is_(None),
                ExtractedField.deleted_at.is_(None),
                ExtractedField.value.is_not(None),
            )
        )
        version: str | None = None
        values: dict[str, str] = {}
        for ver, name, value in rows:
            version = str(ver)
            values[str(name)] = str(value)
        return version, values

    async def replace_corrections(
        self, policy_id: uuid.UUID, rows: list[tuple[str, str | None, str | None]], version: str
    ) -> None:
        """Replace corrections for a policy with (field, extracted, corrected) rows."""
        await self.session.execute(
            delete(FieldCorrection).where(
                FieldCorrection.account_id == self.account_id,
                FieldCorrection.policy_id == policy_id,
            )
        )
        for field, extracted, corrected in rows:
            self.session.add(
                FieldCorrection(
                    account_id=self.account_id,
                    policy_id=policy_id,
                    field=field,
                    extracted_value=extracted,
                    corrected_value=corrected,
                    extractor_version=version,
                )
            )

    def soft_delete(self, policy: Policy) -> None:
        policy.deleted_at = datetime.now().astimezone()

    async def commit(self) -> None:
        await self.session.commit()
