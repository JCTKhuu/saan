"""Filename and content-type helpers shared by the API and worker."""


def clean_filename(name: str | None, default: str = "document.pdf") -> str:
    base = (name or "").replace("\\", "/").rsplit("/", 1)[-1]
    base = "".join(c for c in base if c.isprintable()).strip()
    return base[:255] or default


def content_type_for(sniffed: str, head: bytes) -> str:
    """Canonical content type for a sniffed kind ("pdf", "image", "eml", "msg")."""
    if sniffed == "pdf":
        return "application/pdf"
    if sniffed == "eml":
        return "message/rfc822"
    if sniffed == "msg":
        return "application/vnd.ms-outlook"
    if head.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if head.startswith(b"\x89PNG"):
        return "image/png"
    return "image/heic"
