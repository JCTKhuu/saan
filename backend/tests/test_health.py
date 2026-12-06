import httpx

from saan.config import Settings
from saan.main import create_app


async def test_health() -> None:
    transport = httpx.ASGITransport(app=create_app())
    async with httpx.AsyncClient(transport=transport, base_url="http://t") as c:
        r = await c.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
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
