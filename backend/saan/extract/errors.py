"""Extraction errors.

Each class carries a fixed, user-facing `user_message` (never includes file content):

- ExtractionError: "We couldn't read this document."
- EncryptedPdfError: "This PDF is password protected. Remove the password and upload it again."
- PdfTooLongError: "This PDF has too many pages (limit 50)."
- InvalidPdfError: "This file isn't a readable PDF."
- InvalidImageError: "We couldn't read this image. Use a JPEG, PNG or HEIC photo under 40 MP."
- InvalidEmailError: "We couldn't read this email."
- EmailTooLargeError: "This email has too many attachments or they are too large."
"""

from typing import ClassVar


class ExtractionError(Exception):
    """Base class for document extraction failures."""

    user_message: ClassVar[str] = "We couldn't read this document."


class EncryptedPdfError(ExtractionError):
    """The PDF is password protected."""

    user_message = "This PDF is password protected. Remove the password and upload it again."


class PdfTooLongError(ExtractionError):
    """The PDF exceeds the page limit."""

    user_message = "This PDF has too many pages (limit 50)."


class InvalidPdfError(ExtractionError):
    """The file is not a readable PDF."""

    user_message = "This file isn't a readable PDF."


class InvalidImageError(ExtractionError):
    """The image is unreadable, multi-frame or exceeds the pixel limit."""

    user_message = "We couldn't read this image. Use a JPEG, PNG or HEIC photo under 40 MP."


class InvalidEmailError(ExtractionError):
    """The email could not be parsed."""

    user_message = "We couldn't read this email."


class EmailTooLargeError(ExtractionError):
    """The email exceeds attachment count or size limits."""

    user_message = "This email has too many attachments or they are too large."
