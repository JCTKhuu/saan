import httpx

from saan.config import Settings
from saan.main import create_app


async def test_health() -> None:
    transport = httpx.ASGITransport(app=create_app())
    async with httpx.AsyncClient(transport=transport, base_url="http://t") as c:
        r = await c.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] in ("ok", "degraded")
    assert set(body["checks"]) == {"database", "worker"}
    assert body["version"]


async def test_cors_origin_allowed() -> None:
    origin = "capacitor://localhost"
    app = create_app(Settings(cors_origins=[origin]))
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        r = await c.get("/api/health", headers={"Origin": origin})
    assert r.headers["access-control-allow-origin"] == origin


async def test_no_cors_by_default() -> None:
    app = create_app(Settings(cors_origins=[]))
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        r = await c.get("/api/health", headers={"Origin": "https://x"})
    assert "access-control-allow-origin" not in r.headers


def _dead_db_app() -> object:
    # Port 1 is closed: connection refused immediately.
    return create_app(Settings(database_url="postgresql+asyncpg://u:p@127.0.0.1:1/x"))


async def test_health_degraded_fast_when_db_down() -> None:
    import time

    t = time.monotonic()
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=_dead_db_app()),  # type: ignore[arg-type]
        base_url="http://t",
    ) as c:
        r = await c.get("/api/health")
    assert time.monotonic() - t < 3
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "degraded"
    assert body["version"]
    assert body["checks"]["database"] == {"ok": False, "detail": "Database unavailable"}
    assert body["checks"]["worker"] == {"ok": None, "detail": "unknown"}
    assert "127.0.0.1" not in r.text


async def test_route_maps_db_connection_error_to_503() -> None:
    app = _dead_db_app()
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),  # type: ignore[arg-type]
        base_url="http://t",
    ) as c:
        r = await c.get("/api/policies")
    assert r.status_code == 503
    assert r.json() == {"detail": "Database unavailable"}


async def test_upload_with_db_down_fails_fast() -> None:
    import time

    t = time.monotonic()
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=_dead_db_app()),  # type: ignore[arg-type]
        base_url="http://t",
    ) as c:
        r = await c.post(
            "/api/documents", files=[("files", ("a.pdf", b"%PDF-1.7 x", "application/pdf"))]
        )
    assert r.status_code == 503
    assert time.monotonic() - t < 6
