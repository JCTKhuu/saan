import pytest

from saan.health import worker_status


@pytest.mark.parametrize(
    ("db_ok", "hb", "todo", "expected"),
    [
        (False, 1.0, 500.0, None),
        (True, 5.0, None, True),
        (True, 5.0, 500.0, True),
        (True, 300.0, 120.0, False),
        (True, None, 61.0, False),
        (True, None, 30.0, None),
        (True, None, None, None),
        (True, 300.0, None, False),
        (True, 300.0, 10.0, False),
    ],
)
def test_worker_status(
    db_ok: bool, hb: float | None, todo: float | None, expected: bool | None
) -> None:
    ok, detail = worker_status(db_ok=db_ok, heartbeat_age=hb, oldest_todo_age=todo)
    assert ok is expected
    assert detail
    if not db_ok:
        assert detail == "unknown"
