import uuid
from datetime import date, datetime
from typing import Any, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator
from pydantic.alias_generators import to_camel

from saan.models import DocumentKind, DocumentStatus, Frequency, Policy, PolicyStatus, PolicyType

# Fields that may be edited via PATCH (also those compared for corrections).
EDITABLE_FIELDS = (
    "type",
    "provider",
    "policy_number",
    "insured_item",
    "premium_pence",
    "frequency",
    "start_date",
    "renewal_date",
    "end_date",
    "excess_pence",
)
_NOT_NULL = {"type", "provider", "policy_number", "insured_item", "frequency"}


class CamelModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class UploadResult(CamelModel):
    id: uuid.UUID
    filename: str
    kind: DocumentKind
    status: DocumentStatus
    duplicate: bool


class ChildOut(CamelModel):
    id: uuid.UUID
    filename: str
    kind: DocumentKind
    status: DocumentStatus
    policy_id: uuid.UUID | None
    duplicate: bool


class DocumentOut(CamelModel):
    id: uuid.UUID
    filename: str
    kind: DocumentKind
    parent_id: uuid.UUID | None
    has_preview: bool
    children: list[ChildOut]
    skipped_attachments: int | None
    status: DocumentStatus
    error: str | None
    page_count: int | None
    policy_id: uuid.UUID | None
    created_at: datetime


class SourceOut(CamelModel):
    page: int | None
    snippet: str | None


class PolicyOut(CamelModel):
    id: uuid.UUID
    document_id: uuid.UUID | None
    type: PolicyType
    provider: str
    policy_number: str
    insured_item: str
    premium_pence: int | None
    frequency: Frequency
    start_date: date | None
    renewal_date: date | None
    end_date: date | None
    excess_pence: int | None
    status: PolicyStatus
    confidence: dict[str, float] = {}
    sources: dict[str, SourceOut] = {}

    @classmethod
    def from_model(
        cls,
        p: Policy,
        confidence: dict[str, float] | None = None,
        sources: dict[str, tuple[int | None, str | None]] | None = None,
    ) -> Self:
        return cls(
            id=p.id,
            document_id=p.document_id,
            type=p.type,
            provider=p.provider,
            policy_number=p.policy_number,
            insured_item=p.insured_item,
            premium_pence=p.premium_pence,
            frequency=p.frequency,
            start_date=p.start_date,
            renewal_date=p.renewal_date,
            end_date=p.end_date,
            excess_pence=p.excess_pence,
            status=p.status,
            confidence={to_camel(k): v for k, v in (confidence or {}).items()},
            sources={
                to_camel(k): SourceOut(page=pg, snippet=sn)
                for k, (pg, sn) in (sources or {}).items()
            },
        )


class PolicyPatch(CamelModel):
    type: PolicyType | None = None
    provider: str | None = Field(default=None, max_length=200)
    policy_number: str | None = Field(default=None, max_length=100)
    insured_item: str | None = Field(default=None, max_length=300)
    premium_pence: int | None = Field(default=None, ge=0, le=2_000_000_000)
    frequency: Frequency | None = None
    start_date: date | None = None
    renewal_date: date | None = None
    end_date: date | None = None
    excess_pence: int | None = Field(default=None, ge=0, le=2_000_000_000)

    @model_validator(mode="after")
    def _no_null_required(self) -> Self:
        for name in self.model_fields_set & _NOT_NULL:
            if getattr(self, name) is None:
                raise ValueError(f"{to_camel(name)} cannot be null")
        return self

    def updates(self) -> dict[str, Any]:
        return {n: getattr(self, n) for n in EDITABLE_FIELDS if n in self.model_fields_set}
