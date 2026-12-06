class ExtractionError(Exception):
    """Base class for document extraction failures."""


class EncryptedPdfError(ExtractionError):
    """The PDF is password protected."""


class PdfTooLongError(ExtractionError):
    """The PDF exceeds the page limit."""


class InvalidPdfError(ExtractionError):
    """The file is not a readable PDF."""
