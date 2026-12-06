import hashlib
from pathlib import Path

import pytest

from saan.storage import LocalDiskStore


def test_round_trip_and_dedupe(tmp_path: Path) -> None:
    store = LocalDiskStore(tmp_path)
    data = b"hello"
    digest = store.put(data)
    assert digest == hashlib.sha256(data).hexdigest()
    assert store.put(data) == digest
    assert store.exists(digest)
    assert store.get(digest) == data
    assert (tmp_path / digest[:2] / digest[2:4] / digest).is_file()
    assert [p for p in tmp_path.rglob("*") if p.is_file()] == [
        tmp_path / digest[:2] / digest[2:4] / digest
    ]
    store.delete(digest)
    assert not store.exists(digest)


@pytest.mark.parametrize("bad", ["../etc", "../../etc/passwd", "abc", "A" * 64, ""])
def test_invalid_digest_rejected(tmp_path: Path, bad: str) -> None:
    store = LocalDiskStore(tmp_path)
    for op in (store.get, store.exists, store.delete):
        with pytest.raises(ValueError):
            op(bad)
