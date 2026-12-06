"""UK date and money parsing."""

import re
from datetime import date
from decimal import Decimal

_MONTH_NAMES = (
    "jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?"
    "|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?"
)
_MONTH_NUM = {
    m: i
    for i, m in enumerate(
        ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1
    )
}

# Regex source (no groups captured by callers) for embedding in larger patterns.
DATE_PATTERN = (
    r"(?<!\d)(?:\d{1,2}[/.\-]\d{1,2}[/.\-](?:\d{4}|\d{2})(?!\d)"
    rf"|\d{{1,2}}(?:st|nd|rd|th)?\s++(?:{_MONTH_NAMES})\.?,?\s++\d{{4}}(?!\d))"
)
MONEY_PATTERN = r"£\s*+(?:\d{1,3}(?:,\d{3}){1,4}|\d{1,12})(?:\.\d{1,2})?(?!\d)"

_DATE_RE = re.compile(
    r"(?<!\d)(?:(?P<d1>\d{1,2})[/.\-](?P<m1>\d{1,2})[/.\-](?P<y1>\d{4}|\d{2})(?!\d)"
    rf"|(?P<d2>\d{{1,2}})(?:st|nd|rd|th)?\s++(?P<m2>{_MONTH_NAMES})\.?,?\s++(?P<y2>\d{{4}})(?!\d))",
    re.IGNORECASE,
)
_MONEY_RE = re.compile(
    r"£\s*+(?P<int>\d{1,3}(?:,\d{3}){1,4}|\d{1,12})(?:\.(?P<frac>\d{1,2}))?(?!\d)"
)


def find_dates(text: str) -> list[date]:
    """All valid dates in order. Invalid ones (e.g. 31/02/2026) are skipped."""
    out: list[date] = []
    for m in _DATE_RE.finditer(text):
        try:
            if m["d1"]:
                year = int(m["y1"])
                if year < 100:
                    year += 2000
                out.append(date(year, int(m["m1"]), int(m["d1"])))
            else:
                out.append(date(int(m["y2"]), _MONTH_NUM[m["m2"][:3].lower()], int(m["d2"])))
        except ValueError:
            continue
    return out


def parse_date(text: str) -> date | None:
    dates = find_dates(text)
    return dates[0] if dates else None


def find_money_pence(text: str) -> list[int]:
    out: list[int] = []
    for m in _MONEY_RE.finditer(text):
        amount = Decimal(m["int"].replace(",", "") + "." + (m["frac"] or "0").ljust(2, "0"))
        out.append(int(amount * 100))
    return out


def parse_money_pence(text: str) -> int | None:
    amounts = find_money_pence(text)
    return amounts[0] if amounts else None
