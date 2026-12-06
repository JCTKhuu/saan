from saan.config import get_settings
from saan.jobs.app import app


def test_connector_passes_conninfo_top_level() -> None:
    pool_args = app.connector._pool_args  # pyright: ignore[reportPrivateUsage]
    assert pool_args["conninfo"] == get_settings().psycopg_conninfo
    assert "conninfo" not in pool_args["kwargs"]
    assert pool_args["kwargs"] == {"connect_timeout": 3}
