import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response

from saan.api.deps import get_policies_repo
from saan.api.policy_logic import compute_corrections, validate_for_confirm
from saan.api.schemas import EDITABLE_FIELDS, PolicyOut, PolicyPatch
from saan.models import Policy, PolicyStatus
from saan.repos import PolicyRepository

router = APIRouter(prefix="/policies", tags=["policies"])

Repo = Annotated[PolicyRepository, Depends(get_policies_repo)]


async def _get_or_404(repo: PolicyRepository, policy_id: uuid.UUID) -> Policy:
    policy = await repo.get(policy_id)
    if policy is None:
        raise HTTPException(404, "Policy not found")
    return policy


def _split(
    meta: dict[str, tuple[float, int | None, str | None]] | None,
) -> tuple[dict[str, float], dict[str, tuple[int | None, str | None]]]:
    meta = meta or {}
    return {k: v[0] for k, v in meta.items()}, {k: (v[1], v[2]) for k, v in meta.items()}


async def _out(repo: PolicyRepository, policy: Policy) -> PolicyOut:
    meta = None
    if policy.document_id:
        meta = (await repo.field_meta_by_document([policy.document_id])).get(policy.document_id)
    return PolicyOut.from_model(policy, *_split(meta))


@router.get("", response_model=list[PolicyOut])
async def list_policies(repo: Repo) -> list[PolicyOut]:
    policies = await repo.list_newest_first()
    meta = await repo.field_meta_by_document([p.document_id for p in policies if p.document_id])
    return [
        PolicyOut.from_model(p, *_split(meta.get(p.document_id) if p.document_id else None))
        for p in policies
    ]


@router.get("/{policy_id}", response_model=PolicyOut)
async def get_policy(policy_id: uuid.UUID, repo: Repo) -> PolicyOut:
    return await _out(repo, await _get_or_404(repo, policy_id))


@router.patch("/{policy_id}", response_model=PolicyOut)
async def patch_policy(policy_id: uuid.UUID, body: PolicyPatch, repo: Repo) -> PolicyOut:
    policy = await _get_or_404(repo, policy_id)
    for name, value in body.updates().items():
        setattr(policy, name, value)
    await repo.commit()
    return await _out(repo, policy)


@router.post("/{policy_id}/confirm", response_model=PolicyOut)
async def confirm_policy(policy_id: uuid.UUID, repo: Repo) -> PolicyOut:
    policy = await _get_or_404(repo, policy_id)
    errors = validate_for_confirm(
        provider=policy.provider,
        start_date=policy.start_date,
        renewal_date=policy.renewal_date,
        end_date=policy.end_date,
        premium_pence=policy.premium_pence,
    )
    if errors:
        raise HTTPException(
            422,
            [{"loc": ["body", f], "msg": m, "type": "value_error"} for f, m in errors.items()],
        )
    if policy.document_id:
        version, extracted = await repo.extracted_values(policy.document_id)
        if version is not None:
            current = {n: getattr(policy, n) for n in EDITABLE_FIELDS}
            await repo.replace_corrections(
                policy.id, compute_corrections(current, extracted), version
            )
    policy.status = PolicyStatus.active
    await repo.commit()
    return await _out(repo, policy)


@router.delete("/{policy_id}", status_code=204)
async def delete_policy(policy_id: uuid.UUID, repo: Repo) -> Response:
    policy = await _get_or_404(repo, policy_id)
    repo.soft_delete(policy)
    await repo.commit()
    return Response(status_code=204)
