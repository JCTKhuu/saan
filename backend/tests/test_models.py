import time
import uuid

import pytest
from sqlalchemy import String
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import Mapped, mapped_column

from saan.db.base import Base, SoftDelete, TenantScoped, Timestamps, UUIDv7PK
from saan.models import Account
from saan.repos import TenantRepository


class Thing(UUIDv7PK, Timestamps, SoftDelete, TenantScoped, Base):
    __tablename__ = "thing_test"
    label: Mapped[str] = mapped_column(String(10))


def test_uuid7_pk_time_ordered() -> None:
    ids = []
    for _ in range(5):
        ids.append(Thing.id.default.arg(None))  # type: ignore[union-attr]
        time.sleep(0.002)
    assert all(i.version == 7 for i in ids)
    assert ids == sorted(ids)


def test_tenant_repo_filters_account_and_soft_delete() -> None:
    repo = TenantRepository(None, Thing, uuid.uuid7())  # type: ignore[arg-type]
    sql = str(repo.select_all().compile(dialect=postgresql.dialect()))
    assert "thing_test.account_id =" in sql
    assert "thing_test.deleted_at IS NULL" in sql


def test_tenant_repo_rejects_unscoped_model() -> None:
    with pytest.raises(TypeError):
        TenantRepository(None, Account, uuid.uuid7())  # type: ignore[arg-type]
