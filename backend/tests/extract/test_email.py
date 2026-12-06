import io
import time
from datetime import UTC, datetime
from email.message import EmailMessage
from pathlib import Path

import pytest
from cfbwriter import build_msg
from PIL import Image

from saan.extract.errors import EmailTooLargeError, ExtractionError, InvalidEmailError
from saan.extract.normalise import email as email_mod
from saan.extract.normalise import html_to_text, split_email
from saan.extract.pipeline import extract_text
from saan.extract.sniff import detect_kind

HTML = """<html><head><title>x</title><style>p{color:red}</style></head><body>
<script>alert('SCRIPT-MARKER')</script>
<p>Dear customer,</p><p>Your car policy <b>Policy number: QM-7731-20</b></p>
<table><tr><td>Total annual premium</td><td>£432.10</td></tr></table>
<img src="http://tracker.invalid/p.gif"><a href="http://evil.invalid">link text</a>
</body></html>"""


def jpeg_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (40, 30), "white").save(buf, "JPEG")
    return buf.getvalue()


def make_eml(
    body: str = "hello",
    subtype: str = "plain",
    attachments: list[tuple[str, str, bytes]] | None = None,
) -> EmailMessage:
    msg = EmailMessage()
    msg["From"] = "Sam Example <sam@example.invalid>"
    msg["To"] = "me@example.invalid"
    msg["Subject"] = "Your schedule"
    msg["Date"] = "Mon, 02 Feb 2026 10:30:00 +0000"
    msg.set_content(body, subtype=subtype)
    for name, ctype, data in attachments or []:
        maintype, _, sub = ctype.partition("/")
        msg.add_attachment(data, maintype=maintype, subtype=sub, filename=name)
    return msg


def split(msg: EmailMessage, **kw: int):  # noqa: ANN201
    return split_email(msg.as_bytes(), "eml", **kw)


@pytest.fixture
def pdf_bytes(motor_pdf: Path) -> bytes:
    return motor_pdf.read_bytes()


def test_eml_full(pdf_bytes: bytes) -> None:
    nested = make_eml("inner")
    msg = make_eml(
        HTML,
        "html",
        [
            ("schedule.pdf", "application/pdf", pdf_bytes),
            ("photo.jpg", "image/jpeg", jpeg_bytes()),
            ("bundle.zip", "application/zip", b"PK\x03\x04" + b"\x00" * 30),
        ],
    )
    msg.add_attachment(nested)  # message/rfc822
    parts = split(msg)
    assert parts.subject == "Your schedule"
    assert parts.sender == "Sam Example <sam@example.invalid>"
    assert parts.sent_at == datetime(2026, 2, 2, 10, 30, tzinfo=UTC)
    assert [(a.filename, a.kind) for a in parts.attachments] == [
        ("schedule.pdf", "pdf"),
        ("photo.jpg", "image"),
    ]
    assert parts.attachments[0].data == pdf_bytes
    assert parts.skipped == 2  # zip + nested email
    assert "£432.10" in parts.body_text
    assert "Total annual premium" in parts.body_text
    assert "SCRIPT-MARKER" not in parts.body_text
    assert "color:red" not in parts.body_text
    assert "tracker.invalid" not in parts.body_text
    assert "link text" in parts.body_text
    f = {x.name: x.value for x in extract_text([parts.body_text]).result.fields}
    assert f["premium_pence"] == "43210"
    assert f["policy_number"] == "QM-7731-20"


def test_extract_text_meta() -> None:
    res = extract_text(["Total annual premium £10.00"])
    assert (res.page_count, res.used_ocr) == (1, False)
    assert res.text_chars == len("Total annual premium £10.00")


def test_plain_preferred_over_html_alternative() -> None:
    msg = make_eml("plain version £5")
    msg.add_alternative("<p>html version £6</p>", subtype="html")
    assert "plain version" in split(msg).body_text
    assert "html version" not in split(msg).body_text


def test_disguised_attachment_sniffed_by_content(pdf_bytes: bytes) -> None:
    msg = make_eml(attachments=[
        ("../../etc/photo.jpg", "image/jpeg", pdf_bytes),  # PDF named .jpg
        ("evil.pdf", "application/pdf", b"MZ\x90\x00 not a pdf"),
        ("", "application/pdf", pdf_bytes),
    ])  # fmt: skip
    parts = split(msg)
    assert [(a.filename, a.kind) for a in parts.attachments] == [
        ("photo.jpg", "pdf"),
        ("attachment-3.pdf", "pdf"),
    ]
    assert parts.skipped == 1


def test_too_many_attachments(pdf_bytes: bytes) -> None:
    ok = make_eml(attachments=[(f"{i}.pdf", "application/pdf", pdf_bytes) for i in range(20)])
    assert len(split(ok).attachments) == 20
    bad = make_eml(attachments=[(f"{i}.pdf", "application/pdf", pdf_bytes) for i in range(21)])
    with pytest.raises(EmailTooLargeError):
        split(bad)
    zips = make_eml(attachments=[(f"{i}.zip", "application/zip", b"PK") for i in range(21)])
    with pytest.raises(EmailTooLargeError):  # skipped ones count too
        split(zips)


def test_attachment_too_large(pdf_bytes: bytes) -> None:
    msg = make_eml(attachments=[("a.pdf", "application/pdf", pdf_bytes)])
    assert split(msg, max_attachment_bytes=len(pdf_bytes)).attachments
    with pytest.raises(EmailTooLargeError):
        split(msg, max_attachment_bytes=len(pdf_bytes) - 1)


def test_total_too_large(pdf_bytes: bytes, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(email_mod, "MAX_TOTAL_BYTES", len(pdf_bytes) * 2 - 1)
    msg = make_eml(attachments=[(f"{i}.pdf", "application/pdf", pdf_bytes) for i in range(2)])
    with pytest.raises(EmailTooLargeError):
        split(msg)


@pytest.mark.parametrize("data", [b"", b"hello world", b"\x00\x01\x02" * 100])
def test_invalid_eml(data: bytes) -> None:
    with pytest.raises(InvalidEmailError):
        split_email(data, "eml")


def test_deeply_nested_multipart_rejected() -> None:
    body = "Content-Type: text/plain\r\n\r\nx\r\n"
    for i in range(30):
        b = f"b{i}"
        body = (
            f'Content-Type: multipart/mixed; boundary="{b}"\r\n\r\n--{b}\r\n{body}\r\n--{b}--\r\n'
        )
    raw = ("From: a@example.invalid\r\nSubject: x\r\nMIME-Version: 1.0\r\n" + body).encode()
    with pytest.raises(InvalidEmailError):
        split_email(raw, "eml")


def test_header_injection_and_control_chars_cleaned() -> None:
    raw = b"From: a@example.invalid\r\nSubject: Hi\x07 there\r\n\r\nbody\x00text"
    parts = split_email(raw, "eml")
    assert parts.subject == "Hi there"
    assert "\x00" not in parts.body_text


def test_html_to_text_basics() -> None:
    text = html_to_text("<p>a &amp; b</p><div>c</div><br>d<script>x()</script>&pound;5")
    assert [ln for ln in text.splitlines() if ln] == ["a & b", "c", "d£5"]
    assert "x()" not in text
    assert "£5" in text


def test_body_capped() -> None:
    assert len(split(make_eml("x" * 500_000)).body_text) <= 200_000


# --- .msg ------------------------------------------------------------------------------------
def test_msg_full(pdf_bytes: bytes) -> None:
    ft = int(
        (
            datetime(2026, 2, 2, 10, 30, tzinfo=UTC) - datetime(1601, 1, 1, tzinfo=UTC)
        ).total_seconds()
        * 1e7
    )
    data = build_msg(
        "Your schedule",
        "Total annual premium £432.10",
        "sam@example.invalid",
        [("schedule.pdf", pdf_bytes), ("photo.jpg", jpeg_bytes()), ("x.zip", b"PK\x03\x04abc")],
        sent_filetime=ft,
    )
    assert detect_kind(data[:4096], "mail.msg", None) == "msg"
    parts = split_email(data, "msg")
    assert parts.subject == "Your schedule"
    assert parts.sender == "sam@example.invalid"
    assert parts.sent_at == datetime(2026, 2, 2, 10, 30, tzinfo=UTC)
    assert "£432.10" in parts.body_text
    assert [(a.filename, a.kind) for a in parts.attachments] == [
        ("schedule.pdf", "pdf"),
        ("photo.jpg", "image"),
    ]
    assert parts.attachments[0].data == pdf_bytes
    assert parts.skipped == 1


def test_msg_limits(pdf_bytes: bytes) -> None:
    many = build_msg("s", "b", "a@example.invalid", [(f"{i}.pdf", pdf_bytes) for i in range(21)])
    with pytest.raises(EmailTooLargeError):
        split_email(many, "msg")
    one = build_msg("s", "b", "a@example.invalid", [("a.pdf", pdf_bytes)])
    with pytest.raises(EmailTooLargeError):
        split_email(one, "msg", max_attachment_bytes=10)


@pytest.mark.parametrize(
    "data",
    [
        b"",
        b"plain",
        bytes.fromhex("D0CF11E0A1B11AE1") + b"\x00" * 600,
        bytes.fromhex("D0CF11E0A1B11AE1"),
    ],
)
def test_invalid_msg(data: bytes) -> None:
    with pytest.raises(InvalidEmailError):
        split_email(data, "msg")


def test_msg_without_attachments_or_date() -> None:
    parts = split_email(build_msg("s", "just text", "a@example.invalid", []), "msg")
    assert (parts.body_text, parts.sent_at, parts.attachments, parts.skipped) == (
        "just text",
        None,
        [],
        0,
    )


def test_errors_have_fixed_messages() -> None:
    for exc in (InvalidEmailError, EmailTooLargeError):
        assert issubclass(exc, ExtractionError)
        assert exc.user_message
        assert "\n" not in exc.user_message


# --- timing ------------------------------------------------------------------------------------
@pytest.mark.parametrize(
    "html",
    [
        "<" * 100_000,
        "<div>" * 50_000,
        "&" * 100_000,
        "&#" * 50_000,
        "<script>" + "a" * 100_000,
        "<!--" * 25_000,
        "<a " + 'b="' * 30_000,
        "<p>" + " " * 100_000 + "£",
        "<td>" * 30_000,
    ],
)
def test_html_to_text_hostile_fast(html: str) -> None:
    t = time.perf_counter()
    html_to_text(html)
    assert time.perf_counter() - t < 0.5


def test_split_email_hostile_headers_fast() -> None:
    raw = (
        "From: a@example.invalid\r\n" + "Subject: " + " " * 200_000 + "x\r\n\r\n" + "£" * 100_000
    ).encode()
    t = time.perf_counter()
    split_email(raw, "eml")
    assert time.perf_counter() - t < 0.5
    t = time.perf_counter()
    assert detect_kind((b"X-A: " + b" " * 5000)[:4096], "a.eml", None) is None
    assert time.perf_counter() - t < 0.5


def test_part_bomb_rejected_fast() -> None:
    head = (
        b"From: a@example.invalid\r\nSubject: x\r\nMIME-Version: 1.0\r\n"
        b'Content-Type: multipart/mixed; boundary="b"\r\n\r\n'
    )
    for part in (
        b"--b\r\n\r\n",
        b"--b\n\n",
        b"--b\r\rx\r",
        b"--b\r\nContent-Type: text/plain\r\n\r\n",
    ):
        raw = head + part * (21_000_000 // len(part))
        t = time.perf_counter()
        with pytest.raises((InvalidEmailError, EmailTooLargeError)):
            split_email(raw, "eml")
        assert time.perf_counter() - t < 1


def test_many_content_type_headers_rejected() -> None:
    raw = b"From: a@example.invalid\r\nSubject: x\r\n" + b"\r\nContent-Type: text/plain" * 1500
    with pytest.raises(InvalidEmailError):
        split_email(raw, "eml")


def test_legit_multipart_not_rejected_by_prescan(pdf_bytes: bytes) -> None:
    msg = make_eml(attachments=[(f"{i}.pdf", "application/pdf", pdf_bytes) for i in range(20)])
    assert len(split(msg).attachments) == 20


def test_msg_body_streams_capped(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(email_mod, "MAX_BODY_CHARS", 10_000_000)
    body = "x" * 1_500_000 + " TAIL-MARKER"
    parts = split_email(build_msg("s", body, "a@example.invalid", []), "msg")
    assert len(parts.body_text) == email_mod.MAX_MSG_TEXT_BYTES // 2  # UTF-16: 2 bytes/char
    assert "TAIL-MARKER" not in parts.body_text
