"""Temporary auth: a single default account. Replaced by OIDC later."""

import asyncio
import uuid

from fastapi import Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from saan.models import Account, Membership, Role, User

DEFAULT_ISSUER = "local"
DEFAULT_SUBJECT = "default"

_lock = asyncio.Lock()


async def ensure_default_account(session: AsyncSession) -> uuid.UUID:
    """Idempotently create the default account, user and membership; return the account id."""
    user = await session.scalar(
        select(User).where(User.oidc_issuer == DEFAULT_ISSUER, User.oidc_subject == DEFAULT_SUBJECT)
    )
    if user is None:
        user = User(
            oidc_issuer=DEFAULT_ISSUER,
            oidc_subject=DEFAULT_SUBJECT,
            email="default@localhost",
            display_name="Default",
        )
        session.add(user)
        await session.flush()
    account_id = await session.scalar(
        select(Membership.account_id).where(Membership.user_id == user.id).limit(1)
    )
    if account_id is None:
        account = Account(name="Default")
        session.add(account)
        await session.flush()
        session.add(Membership(account_id=account.id, user_id=user.id, role=Role.owner))
        account_id = account.id
    await session.commit()
    return account_id


async def seed_default_account(
    app_state: object, factory: async_sessionmaker[AsyncSession]
) -> uuid.UUID:
    cached: uuid.UUID | None = getattr(app_state, "default_account_id", None)
    if cached is not None:
        return cached
    async with _lock:
        cached = getattr(app_state, "default_account_id", None)
        if cached is None:
            async with factory() as session:
                cached = await ensure_default_account(session)
            app_state.default_account_id = cached  # type: ignore[attr-defined]
    return cached


async def get_current_account_id(request: Request) -> uuid.UUID:
    return await seed_default_account(request.app.state, request.app.state.session_factory)
