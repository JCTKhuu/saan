import httpx

from saan.api.limits import BodyLimitMiddleware
from saan.config import Settings
from saan.main import create_app

MB = 1024 * 1024


def _client(app: object) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t")  # type: ignore[arg-type]


async def test_content_length_over_limit_413() -> None:
    app = create_app(Settings(max_upload_mb=1))  # limit = 10 * 1MB + 1MB
    async with _client(app) as c:
        r = await c.post("/api/documents", content=b"x" * (11 * MB + 1))
        assert r.status_code == 413
        r = await c.get("/api/health")
        assert r.status_code == 200


async def test_streamed_body_counted_without_content_length() -> None:
    reached: list[int] = []

    async def inner(scope: dict, receive, send) -> None:  # type: ignore[no-untyped-def]
        total = 0
        while True:
            msg = await receive()
            total += len(msg.get("body", b""))
            if not msg.get("more_body"):
                break
        reached.append(total)
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"ok"})

    app = BodyLimitMiddleware(inner, max_bytes=100)  # type: ignore[arg-type]

    async def stream(n: int):  # type: ignore[no-untyped-def]
        for _ in range(n):
            yield b"x" * 40

    async with _client(app) as c:
        assert (await c.post("/", content=stream(2))).status_code == 200
        assert (await c.post("/", content=stream(3))).status_code == 413


async def test_chunked_multipart_over_limit_413() -> None:
    app = create_app(Settings(max_upload_mb=1))
    boundary = "bnd"

    async def body():  # type: ignore[no-untyped-def]
        disp = 'Content-Disposition: form-data; name="files"; filename="a.pdf"'
        yield f"--{boundary}\r\n{disp}\r\n\r\n".encode()
        for _ in range(12):
            yield b"x" * MB
        yield f"\r\n--{boundary}--\r\n".encode()

    async with _client(app) as c:
        r = await c.post(
            "/api/documents",
            content=body(),
            headers={"content-type": f"multipart/form-data; boundary={boundary}"},
        )
    assert r.status_code == 413
