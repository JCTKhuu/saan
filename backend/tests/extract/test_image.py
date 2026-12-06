import io
import struct
import time
import zlib
from pathlib import Path

import pdfplumber
import pytest
from PIL import Image, ImageDraw, ImageFont

from saan.extract.errors import InvalidImageError
from saan.extract.normalise import image_to_pdf
from saan.extract.pipeline import extract_pdf

_VERA = Path(__import__("reportlab").__file__).parent / "fonts" / "Vera.ttf"


def jpeg(size: tuple[int, int] = (300, 200), orientation: int | None = None) -> bytes:
    img = Image.new("RGB", size, (200, 220, 240))
    ImageDraw.Draw(img).rectangle((0, 0, 40, 40), fill=(255, 0, 0))
    exif = img.getexif()
    exif[0x010E] = "SECRET-DESCRIPTION-MARKER"
    if orientation:
        exif[0x0112] = orientation
    buf = io.BytesIO()
    img.save(buf, "JPEG", exif=exif)
    return buf.getvalue()


def page_size(pdf: bytes, tmp_path: Path) -> tuple[float, float]:
    p = tmp_path / "o.pdf"
    p.write_bytes(pdf)
    with pdfplumber.open(p) as doc:
        assert len(doc.pages) == 1
        return float(doc.pages[0].width), float(doc.pages[0].height)


def test_jpeg_exif_rotation_applied_and_metadata_stripped(tmp_path: Path) -> None:
    landscape = jpeg(orientation=None)
    rotated = jpeg(orientation=6)  # stored landscape, displayed portrait
    w0, h0 = page_size(image_to_pdf(landscape), tmp_path)
    w1, h1 = page_size(image_to_pdf(rotated), tmp_path)
    assert w0 > h0
    assert h1 > w1
    out = image_to_pdf(rotated)
    assert out.startswith(b"%PDF-")
    assert b"SECRET-DESCRIPTION-MARKER" not in out
    assert b"Exif" not in out


def test_all_metadata_stripped(tmp_path: Path) -> None:
    img = Image.new("RGB", (80, 60), "white")
    exif = img.getexif()
    exif[0x010E] = "EXIF-MARKER"
    buf = io.BytesIO()
    img.save(
        buf,
        "JPEG",
        comment=b"COMMENT-MARKER",
        exif=exif,
        icc_profile=b"ICC-MARKER" + b"\x00" * 200,
        xmp=b"<x:xmpmeta>XMP-MARKER</x:xmpmeta>",
    )
    src = buf.getvalue()
    for marker in (b"COMMENT-MARKER", b"EXIF-MARKER", b"ICC-MARKER", b"XMP-MARKER"):
        assert marker in src  # fixture really carries them
    out = image_to_pdf(src)
    for marker in (b"COMMENT-MARKER", b"EXIF-MARKER", b"ICC-MARKER", b"XMP-MARKER", b"Exif"):
        assert marker not in out
    gray = io.BytesIO()
    Image.new("L", (20, 20)).save(gray, "JPEG", comment=b"COMMENT-MARKER")
    assert b"COMMENT-MARKER" not in image_to_pdf(gray.getvalue())


def test_png_with_alpha_and_palette() -> None:
    for mode in ("RGBA", "P", "L", "LA"):
        buf = io.BytesIO()
        Image.new(mode, (50, 40)).save(buf, "PNG")
        assert image_to_pdf(buf.getvalue()).startswith(b"%PDF-")


def test_heic_roundtrip() -> None:
    pillow_heif = pytest.importorskip("pillow_heif")
    buf = io.BytesIO()
    try:
        pillow_heif.from_pillow(Image.new("RGB", (64, 48), "white")).save(buf, quality=80)
    except Exception as exc:  # no HEVC encoder in this build
        pytest.skip(f"cannot write HEIC: {exc}")
    data = buf.getvalue()
    assert data[4:8] == b"ftyp"
    assert image_to_pdf(data).startswith(b"%PDF-")


def _png_declaring(width: int, height: int) -> bytes:
    def chunk(tag: bytes, body: bytes) -> bytes:
        return struct.pack(">I", len(body)) + tag + body + struct.pack(">I", zlib.crc32(tag + body))

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IEND", b"")


@pytest.mark.parametrize("dims", [(100_000, 100_000), (7_000, 6_000), (2**31 - 1, 2**31 - 1)])
def test_decompression_bomb_rejected_fast(dims: tuple[int, int]) -> None:
    data = _png_declaring(*dims)
    assert len(data) < 100
    t = time.perf_counter()
    with pytest.raises(InvalidImageError):
        image_to_pdf(data)
    assert time.perf_counter() - t < 1


def test_just_under_limit_dimensions_not_rejected_for_size() -> None:
    # 6000x6000 = 36 MP passes the size gate (then fails on truncated pixel data).
    with pytest.raises(InvalidImageError, match="unreadable"):
        image_to_pdf(_png_declaring(6_000, 6_000))


def test_multi_frame_rejected() -> None:
    frames = [Image.new("RGB", (20, 20), c) for c in ("red", "blue")]
    buf = io.BytesIO()
    frames[0].save(buf, "GIF", save_all=True, append_images=frames[1:])
    with pytest.raises(InvalidImageError):
        image_to_pdf(buf.getvalue())
    buf = io.BytesIO()
    frames[0].save(buf, "PNG", save_all=True, append_images=frames[1:])  # APNG
    with pytest.raises(InvalidImageError):
        image_to_pdf(buf.getvalue())


@pytest.mark.parametrize("data", [b"", b"not an image", b"\xff\xd8\xff" + b"\x00" * 50])
def test_garbage_rejected(data: bytes) -> None:
    with pytest.raises(InvalidImageError):
        image_to_pdf(data)


def test_truncated_jpeg_rejected() -> None:
    with pytest.raises(InvalidImageError):
        image_to_pdf(jpeg()[:200])


@pytest.mark.ocr
def test_ocr_round_trip_from_photo(tmp_path: Path) -> None:
    lines = [
        "MOTOR INSURANCE SCHEDULE",
        "Insurer: Zephyrline Motor Insurance Ltd",
        "Policy number: ZL481516",
        "Vehicle: Vauxhall Corsa",
        "Period of insurance: 05/04/2026 to 04/04/2027",
        "Total annual premium: £612.40",
    ]
    img = Image.new("RGB", (1700, 900), "white")
    draw = ImageDraw.Draw(img)
    font = ImageFont.truetype(str(_VERA), 44)
    for i, line in enumerate(lines):
        draw.text((60, 60 + i * 100), line, fill="black", font=font)
    exif = img.getexif()
    exif[0x0112] = 1
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=92, exif=exif)

    pdf = tmp_path / "photo.pdf"
    pdf.write_bytes(image_to_pdf(buf.getvalue()))
    res = extract_pdf(pdf)
    f = {x.name: x.value for x in res.result.fields}
    assert res.used_ocr
    assert f["policy_number"] == "ZL481516"
    assert f["premium_pence"] == "61240"
    assert f["start_date"] == "2026-04-05"
    assert f["type"] == "car"
