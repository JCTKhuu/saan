"""Photo to PDF conversion for OCR."""

import io
import warnings

from pi_heif import register_heif_opener  # type: ignore[import-untyped]
from PIL import Image, ImageOps, UnidentifiedImageError

from saan.extract.errors import InvalidImageError

MAX_PIXELS = 40_000_000
_PDF_DPI = 300
_JPEG_QUALITY = 90

register_heif_opener()
Image.MAX_IMAGE_PIXELS = MAX_PIXELS


def image_to_pdf(data: bytes) -> bytes:
    """Convert a JPEG/PNG/HEIC photo to a one-page PDF.

    EXIF orientation is applied and all metadata dropped (pixels are copied to a fresh image).
    Raises InvalidImageError if unreadable, above 40 MP, or animated/multi-frame. MPO and HEIF
    files use their primary image.
    """
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(data)) as img:
                if img.width * img.height > MAX_PIXELS:
                    raise InvalidImageError("image exceeds pixel limit")
                if img.format not in ("MPO", "HEIF") and getattr(img, "n_frames", 1) > 1:
                    raise InvalidImageError("multi-frame images are not supported")
                img.load()
                upright = ImageOps.exif_transpose(img)
                if upright.mode in ("RGBA", "LA", "P"):
                    rgba = upright.convert("RGBA")
                    flat = Image.new("RGB", rgba.size, "white")
                    flat.paste(rgba, mask=rgba.getchannel("A"))
                    clean = flat
                else:
                    mode = "L" if upright.mode == "L" else "RGB"
                    clean = Image.new(mode, upright.size)  # fresh image: no info/comment/ICC/XMP
                    clean.paste(upright.convert(mode))
                out = io.BytesIO()
                clean.save(out, "PDF", resolution=_PDF_DPI, quality=_JPEG_QUALITY)
                return out.getvalue()
    except InvalidImageError:
        raise
    except (Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
        raise InvalidImageError("image exceeds pixel limit") from exc
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError, EOFError, MemoryError) as exc:
        raise InvalidImageError(f"unreadable image: {type(exc).__name__}") from exc
