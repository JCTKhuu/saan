"""Split .eml / .msg emails into body text and supported attachments (no network, no recursion)."""

import os
import re
import struct
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from email import message_from_bytes, policy
from email.message import EmailMessage, Message
from html.parser import HTMLParser
from typing import Any, Literal

import olefile

from saan.extract.errors import EmailTooLargeError, InvalidEmailError
from saan.extract.sniff import detect_kind

MAX_ATTACHMENTS = 20
MAX_TOTAL_BYTES = 100 * 1024 * 1024
DEFAULT_MAX_ATTACHMENT_BYTES = 20 * 1024 * 1024
MAX_BODY_CHARS = 200_000
_MAX_DEPTH = 20
_MAX_PARTS = 500
MAX_MSG_TEXT_BYTES = 1_000_000
_CTRL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")


@dataclass(frozen=True)
class Attachment:
    filename: str
    data: bytes
    kind: Literal["pdf", "image"]


@dataclass(frozen=True)
class EmailParts:
    subject: str | None
    sent_at: datetime | None
    sender: str | None
    body_text: str
    attachments: list[Attachment] = field(default_factory=list)
    skipped: int = 0


class _HtmlText(HTMLParser):
    """HTML to text. Never fetches anything; scripts, styles and head content are dropped."""

    _SKIP = {"script", "style", "head", "title", "noscript", "template", "iframe", "object"}
    _BLOCK = {"p", "div", "br", "tr", "li", "ul", "ol", "table", "h1", "h2", "h3", "h4", "h5",
              "h6", "section", "article", "blockquote", "hr"}  # fmt: skip

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in self._SKIP:
            self._skip_depth += 1
        elif tag in self._BLOCK:
            self.parts.append("\n")
        elif tag in ("td", "th"):
            self.parts.append(" ")

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in self._BLOCK:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in self._SKIP:
            self._skip_depth = max(0, self._skip_depth - 1)
        elif tag in self._BLOCK:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self._skip_depth:
            self.parts.append(data)


def html_to_text(html: str) -> str:
    parser = _HtmlText()
    try:
        parser.feed(html[: MAX_BODY_CHARS * 4])
        parser.close()
    except Exception as exc:  # html.parser is lenient; defensive
        raise InvalidEmailError("unparseable HTML body") from exc
    return _tidy("".join(parser.parts))


def _tidy(text: str) -> str:
    text = _CTRL.sub("", text.replace("\r\n", "\n").replace("\r", "\n").replace("\xa0", " "))
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r" ?\n ?", "\n", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()[:MAX_BODY_CHARS]


def _clean_header(value: object, limit: int = 500) -> str | None:
    if value is None:
        return None
    text = _CTRL.sub("", " ".join(str(value).split()))
    return text[:limit] or None


def _safe_filename(name: str | None, kind: str, index: int) -> str:
    base = os.path.basename((name or "").replace("\\", "/"))
    base = _CTRL.sub("", base).strip(" .")[:200]
    if base:
        return base
    return f"attachment-{index}.{'pdf' if kind == 'pdf' else 'jpg'}"


class _Collector:
    def __init__(self, max_attachment_bytes: int) -> None:
        self.max_attachment_bytes = max_attachment_bytes
        self.attachments: list[Attachment] = []
        self.skipped = 0
        self.seen = 0  # all attachment candidates, supported or not
        self.total = 0

    def add(self, filename: str | None, content_type: str | None, data: bytes) -> None:
        self.seen += 1
        if self.seen > MAX_ATTACHMENTS:
            raise EmailTooLargeError(f"more than {MAX_ATTACHMENTS} attachments")
        if len(data) > self.max_attachment_bytes:
            raise EmailTooLargeError("attachment too large")
        self.total += len(data)
        if self.total > MAX_TOTAL_BYTES:
            raise EmailTooLargeError("attachments too large in total")
        kind = detect_kind(data[:4096], filename or "", content_type)
        if kind not in ("pdf", "image"):
            self.skipped += 1  # unsupported type or nested email
            return
        self.attachments.append(Attachment(_safe_filename(filename, kind, self.seen), data, kind))


def _payload_text(part: Message) -> str:
    raw = part.get_payload(decode=True)
    if not isinstance(raw, bytes):
        return ""
    charset = part.get_content_charset() or "utf-8"
    try:
        return raw.decode(charset, "replace")
    except LookupError:
        return raw.decode("utf-8", "replace")


def _walk_eml(root: Message, col: _Collector, plain: list[str], html: list[str]) -> None:
    stack: list[tuple[Message, int]] = [(root, 0)]
    parts_seen = 0
    while stack:
        part, depth = stack.pop()
        parts_seen += 1
        if depth > _MAX_DEPTH or parts_seen > _MAX_PARTS:
            raise InvalidEmailError("email structure too complex")
        ctype = part.get_content_type()
        if ctype.startswith("message/"):
            col.seen += 1
            col.skipped += 1  # nested email: never recursed into
            if col.seen > MAX_ATTACHMENTS:
                raise EmailTooLargeError(f"more than {MAX_ATTACHMENTS} attachments")
            continue
        if part.is_multipart():
            children = part.get_payload()
            if isinstance(children, list):
                stack.extend((c, depth + 1) for c in reversed(children) if not isinstance(c, str))
            continue
        disposition = (part.get_content_disposition() or "").lower()
        filename = part.get_filename()
        if ctype in ("text/plain", "text/html") and disposition != "attachment" and not filename:
            (plain if ctype == "text/plain" else html).append(_payload_text(part))
            continue
        data = part.get_payload(decode=True)
        if isinstance(data, bytes):
            col.add(filename, ctype, data)


def _prescan(data: bytes) -> None:
    """Reject part bombs before the (slow, memory-hungry) MIME parser runs."""
    limit = 2 * _MAX_PARTS
    boundaries = data.count(b"\n--") + data.count(b"\r--")
    if boundaries > limit or data.lower().count(b"\ncontent-type:") > limit:
        raise InvalidEmailError("email structure too complex")


def _split_eml(data: bytes, max_attachment_bytes: int) -> EmailParts:
    _prescan(data)
    try:
        msg = message_from_bytes(data, policy=policy.default)
    except Exception as exc:
        raise InvalidEmailError("unparseable email") from exc
    if not isinstance(msg, EmailMessage) or not (msg["from"] or msg["subject"] or msg["date"]):
        raise InvalidEmailError("not an email")
    col = _Collector(max_attachment_bytes)
    plain: list[str] = []
    html: list[str] = []
    try:
        _walk_eml(msg, col, plain, html)
    except EmailTooLargeError, InvalidEmailError:
        raise
    except Exception as exc:
        raise InvalidEmailError("unparseable email structure") from exc

    body = _tidy("\n\n".join(plain))
    if not body and html:
        body = html_to_text("\n".join(html))
    sent_at: datetime | None = None
    try:
        header = msg["date"]
        sent_at = header.datetime if header is not None else None
    except Exception:
        sent_at = None
    return EmailParts(
        subject=_clean_header(msg["subject"]),
        sent_at=sent_at,
        sender=_clean_header(msg["from"], 300),
        body_text=body,
        attachments=col.attachments,
        skipped=col.skipped,
    )


# --- .msg (OLE compound file, parsed with olefile) --------------------------------------------
def _stream(ole: Any, base: str, tag: str) -> bytes | None:
    """Read property stream `tag` (4 hex chars), capped at MAX_MSG_TEXT_BYTES."""
    for typ in ("001F", "001E", "0102"):
        path = f"{base}__substg1.0_{tag}{typ}"
        if ole.exists(path):
            return bytes(ole.openstream(path).read(MAX_MSG_TEXT_BYTES))
    return None


def _text(raw: bytes | None, wide: bool) -> str | None:
    if raw is None:
        return None
    return raw.decode("utf-16-le" if wide else "cp1252", "replace").rstrip("\x00")


def _msg_text(ole: Any, base: str, tag: str) -> str | None:
    if ole.exists(f"{base}__substg1.0_{tag}001F"):
        return _text(_stream(ole, base, tag), wide=True)
    if ole.exists(f"{base}__substg1.0_{tag}001E"):
        return _text(_stream(ole, base, tag), wide=False)
    return None


def _msg_time(ole: Any) -> datetime | None:
    name = "__properties_version1.0"
    if not ole.exists(name) or ole.get_size(name) > 1_000_000:
        return None
    raw = ole.openstream(name).read()
    for off in range(32, len(raw) - 15, 16):
        tag, _flags, value = struct.unpack_from("<IIQ", raw, off)
        if tag in (0x00390040, 0x0E060040):
            try:
                return datetime(1601, 1, 1, tzinfo=UTC) + timedelta(microseconds=value // 10)
            except OverflowError:
                return None
    return None


def _split_msg(data: bytes, max_attachment_bytes: int) -> EmailParts:
    try:
        if not olefile.isOleFile(data):
            raise InvalidEmailError("not an OLE file")
        ole: Any = olefile.OleFileIO(data)
    except InvalidEmailError:
        raise
    except Exception as exc:
        raise InvalidEmailError("unparseable .msg") from exc
    try:
        if not any(
            e[0].startswith("__substg1.0_") for e in ole.listdir(streams=True, storages=False)
        ):
            raise InvalidEmailError("not an Outlook message")
        subject = _msg_text(ole, "", "0037")
        body = _msg_text(ole, "", "1000") or ""
        if not body.strip() and ole.exists("__substg1.0_10130102"):
            body = html_to_text(_text(_stream(ole, "", "1013"), wide=False) or "")
        sender = (
            _msg_text(ole, "", "5D01") or _msg_text(ole, "", "0C1F") or _msg_text(ole, "", "0C1A")
        )
        col = _Collector(max_attachment_bytes)
        attach_dirs = sorted(
            {
                e[0]
                for e in ole.listdir(streams=True, storages=True)
                if e[0].startswith("__attach_version1.0_")
            }
        )
        for d in attach_dirs:
            base = f"{d}/"
            if not ole.exists(f"{base}__substg1.0_37010102"):
                col.seen += 1
                col.skipped += 1  # embedded message or no data
                if col.seen > MAX_ATTACHMENTS:
                    raise EmailTooLargeError(f"more than {MAX_ATTACHMENTS} attachments")
                continue
            size = ole.get_size(f"{base}__substg1.0_37010102")
            if size > max_attachment_bytes:
                raise EmailTooLargeError("attachment too large")
            payload = ole.openstream(f"{base}__substg1.0_37010102").read()
            name = _msg_text(ole, base, "3707") or _msg_text(ole, base, "3704")
            col.add(name, _msg_text(ole, base, "370E"), payload)
        return EmailParts(
            subject=_clean_header(subject),
            sent_at=_msg_time(ole),
            sender=_clean_header(sender, 300),
            body_text=_tidy(body),
            attachments=col.attachments,
            skipped=col.skipped,
        )
    except EmailTooLargeError, InvalidEmailError:
        raise
    except Exception as exc:
        raise InvalidEmailError("unparseable .msg") from exc
    finally:
        ole.close()


def split_email(
    data: bytes,
    kind: Literal["eml", "msg"],
    *,
    max_attachment_bytes: int = DEFAULT_MAX_ATTACHMENT_BYTES,
) -> EmailParts:
    """Split an email into text and pdf/image attachments.

    Limits: 20 attachments, each <= max_attachment_bytes, 100 MB total; nested emails and
    unsupported types are counted in `skipped`. Raises InvalidEmailError, EmailTooLargeError.
    """
    if kind == "eml":
        return _split_eml(data, max_attachment_bytes)
    return _split_msg(data, max_attachment_bytes)
