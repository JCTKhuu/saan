import pytest

from saan.extract.sniff import detect_kind

EML = b"From: a@example.invalid\r\nTo: b@example.invalid\r\nSubject: Hi\r\n\r\nbody"
OLE = bytes.fromhex("D0CF11E0A1B11AE1") + b"\x00" * 100


def heic(brand: bytes) -> bytes:
    return b"\x00\x00\x00\x18ftyp" + brand + b"\x00\x00\x00\x00" + brand


@pytest.mark.parametrize(
    ("head", "name", "ctype", "expected"),
    [
        (b"%PDF-1.7\n...", "a.pdf", "application/pdf", "pdf"),
        (b"\xff\xd8\xff\xe0\x00\x10JFIF", "a.jpg", "image/jpeg", "image"),
        (b"\x89PNG\r\n\x1a\n", "a.png", None, "image"),
        (heic(b"heic"), "a.heic", "image/heic", "image"),
        (heic(b"heix"), "a.heif", None, "image"),
        (heic(b"hevc"), "a", None, "image"),
        (heic(b"mif1"), "a.heic", None, "image"),
        (heic(b"msf1"), "a.heic", None, "image"),
        (EML, "mail.eml", "message/rfc822", "eml"),
        (EML, "mail.EML", None, "eml"),
        (EML, "mail.bin", "message/rfc822; charset=utf-8", "eml"),
        (OLE, "mail.msg", "application/vnd.ms-outlook", "msg"),
        (OLE, "MAIL.MSG", None, "msg"),
        # disguised or unsupported
        (b"%PDF-1.7\n", "photo.jpg", "image/jpeg", "pdf"),
        (b"\xff\xd8\xff\xe0", "scan.pdf", "application/pdf", "image"),
        (b"hello, this is just text\n", "mail.eml", "message/rfc822", None),
        (b"From: only one header\n\nbody", "mail.eml", None, None),
        (EML, "notes.txt", "text/plain", None),
        (EML, "mail.eml.exe", None, None),
        (b"From: a\nSubject: b\n\x00\x01binary", "mail.eml", None, None),
        (OLE, "document.doc", "application/msword", None),
        (b"PK\x03\x04", "x.zip", "application/zip", None),
        (b"PK\x03\x04", "x.pdf", "application/pdf", None),
        (heic(b"avif"), "a.avif", "image/avif", None),
        (b"GIF89a", "a.gif", "image/gif", None),
        (b"", "empty.pdf", "application/pdf", None),
        (b"%PD", "short.pdf", None, None),
    ],
)
def test_detect_kind(head: bytes, name: str, ctype: str | None, expected: str | None) -> None:
    assert detect_kind(head, name, ctype) == expected


def test_eml_header_folding_and_bom() -> None:
    head = b"\xef\xbb\xbfReceived: from x\r\n by y\r\nSubject: Hi\r\n\r\n"
    assert detect_kind(head, "a.eml", None) == "eml"


def test_eml_header_block_must_be_headers() -> None:
    assert detect_kind(b"Subject: x\nfrom: y\nthis is prose\n", "a.eml", None) is None
