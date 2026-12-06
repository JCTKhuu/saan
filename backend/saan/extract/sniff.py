"""Server-side file kind detection from magic bytes (never extension alone)."""

from typing import Literal

Kind = Literal["pdf", "image", "eml", "msg"]

_OLE_MAGIC = bytes.fromhex("D0CF11E0A1B11AE1")
_HEIC_BRANDS = {b"heic", b"heix", b"hevc", b"mif1", b"msf1"}
_EML_HEADERS = {
    "from", "to", "subject", "date", "mime-version", "received", "message-id", "return-path",
    "content-type", "reply-to", "cc",
}  # fmt: skip
_HEAD_BYTES = 4096


def _looks_like_rfc822(head: bytes) -> bool:
    head = head[:_HEAD_BYTES].removeprefix(b"\xef\xbb\xbf")
    if b"\x00" in head:
        return False
    text = head.decode("latin-1")
    seen: set[str] = set()
    for line in text.splitlines():
        if not line.strip():
            break  # end of header block
        if line[0] in " \t":
            continue  # folded continuation
        name, sep, _ = line.partition(":")
        if not sep or not name.isascii() or not name.replace("-", "").isalnum():
            return False
        seen.add(name.lower())
    return len(seen & _EML_HEADERS) >= 2


def detect_kind(head: bytes, filename: str, content_type: str | None) -> Kind | None:
    """Detect the upload kind; None means unsupported (HTTP 415)."""
    if head.startswith(b"%PDF-"):
        return "pdf"
    if head.startswith((b"\xff\xd8\xff", b"\x89PNG")):
        return "image"
    if head[4:8] == b"ftyp" and head[8:12] in _HEIC_BRANDS:
        return "image"
    name = filename.lower()
    if head.startswith(_OLE_MAGIC):
        return "msg" if name.endswith(".msg") else None
    ctype = (content_type or "").split(";")[0].strip().lower()
    if (name.endswith(".eml") or ctype == "message/rfc822") and _looks_like_rfc822(head):
        return "eml"
    return None
