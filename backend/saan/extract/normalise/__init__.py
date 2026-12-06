"""Text and file normalisation (dates, currency, images, emails) ahead of extraction."""

from saan.extract.normalise.email import Attachment, EmailParts, html_to_text, split_email
from saan.extract.normalise.image import image_to_pdf
from saan.extract.normalise.parsers import (
    DATE_PATTERN,
    MONEY_PATTERN,
    find_dates,
    find_money_pence,
    parse_date,
    parse_money_pence,
)

__all__ = [
    "DATE_PATTERN",
    "MONEY_PATTERN",
    "Attachment",
    "EmailParts",
    "find_dates",
    "find_money_pence",
    "html_to_text",
    "image_to_pdf",
    "parse_date",
    "parse_money_pence",
    "split_email",
]
