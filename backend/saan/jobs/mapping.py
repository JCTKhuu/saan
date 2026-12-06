"""Pure mapping of extraction output to draft Policy column values."""

import re
from datetime import date
from typing import Any

from saan.extract.base import ExtractionResult
from saan.extract.errors import ExtractionError
from saan.models import Frequency, PolicyType

_MAX_INT = 2_000_000_000


def _int(value: str | None) -> int | None:
    try:
        n = int(str(value).strip())
    except TypeError, ValueError:
        return None
    return n if 0 <= n <= _MAX_INT else None


def _date(value: str | None) -> date | None:
    try:
        return date.fromisoformat(str(value).strip())
    except ValueError:
        return None


def _enum[E: (PolicyType, Frequency)](cls: type[E], value: str | None, default: E) -> E:
    try:
        return cls(str(value).strip().lower())
    except ValueError:
        return default


def draft_policy_values(result: ExtractionResult) -> dict[str, Any]:
    """Policy column values from extracted fields; missing/invalid fall back to defaults."""
    best: dict[str, str | None] = {}
    conf: dict[str, float] = {}
    for f in result.fields:
        if f.name not in best or f.confidence > conf[f.name]:
            best[f.name], conf[f.name] = f.value, f.confidence
    return {
        "type": _enum(PolicyType, best.get("type"), PolicyType.other),
        "provider": (best.get("provider") or "").strip()[:200],
        "policy_number": (best.get("policy_number") or "").strip()[:100],
        "insured_item": (best.get("insured_item") or "").strip()[:300],
        "premium_pence": _int(best.get("premium_pence")),
        "frequency": _enum(Frequency, best.get("frequency"), Frequency.annual),
        "start_date": _date(best.get("start_date")),
        "renewal_date": _date(best.get("renewal_date")),
        "end_date": _date(best.get("end_date")),
        "excess_pence": _int(best.get("excess_pence")),
    }


_AMOUNT = re.compile(r"£\s?\d")
_KEYWORD = re.compile(r"\b(?:policy|insur\w*|premium|renewal|cover)\b", re.IGNORECASE)


def has_policy_signals(text: str) -> bool:
    """True if text has both a £ amount and an insurance keyword."""
    return _AMOUNT.search(text) is not None and _KEYWORD.search(text) is not None


def user_error_message(exc: Exception) -> str:
    """Fixed user-facing text; never exposes raw exception text."""
    if isinstance(exc, ExtractionError):
        return exc.user_message
    return "Processing failed"
