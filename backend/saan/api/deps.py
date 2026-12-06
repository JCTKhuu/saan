import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from saan.auth.deps import get_current_account_id
from saan.config import Settings
from saan.repos import DocumentRepository, PolicyRepository
from saan.storage import BlobStore

Enqueue = Callable[[uuid.UUID], Awaitable[None]]


def get_settings_dep(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    async with request.app.state.session_factory() as session:
        yield session


def get_store(request: Request) -> BlobStore:
    store: BlobStore = request.app.state.store
    return store


def get_enqueue(request: Request) -> Enqueue:
    enqueue: Enqueue = request.app.state.enqueue
    return enqueue


AccountId = Annotated[uuid.UUID, Depends(get_current_account_id)]
Session = Annotated[AsyncSession, Depends(get_session)]


def get_documents_repo(session: Session, account_id: AccountId) -> DocumentRepository:
    return DocumentRepository(session, account_id)


def get_policies_repo(session: Session, account_id: AccountId) -> PolicyRepository:
    return PolicyRepository(session, account_id)
