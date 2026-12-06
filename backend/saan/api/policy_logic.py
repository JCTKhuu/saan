"""Pure policy rules: confirm validation and correction diffing."""

from collections.abc import Mapping
from datetime import date
from typing import Any

from saan.api.schemas import EDITABLE_FIELDS

_STOP_WORDS = {"your", "our", "the", "my", "this", "that", "we", "us", "you", "a", "an", "and"}


def validate_for_confirm(
    *,
    provider: str,
    start_date: date | None,
    renewal_date: date | None,
    end_date: date | None,
    premium_pence: int | None,
) -> dict[str, str]:
    """Return camelCase field -> message; empty when valid."""
    errors: dict[str, str] = {}
    name = provider.strip()
    if not name:
        errors["provider"] = "Enter the insurer name"
    elif name.lower() in _STOP_WORDS:
        errors["provider"] = f'"{name}" is not an insurer name; enter the insurer'
    if start_date is None:
        errors["startDate"] = "Enter the start date"
    if premium_pence is None:
        errors["premiumPence"] = "Enter the premium"
    elif premium_pence < 0:
        errors["premiumPence"] = "Premium must not be negative"
    if renewal_date is None and end_date is None:
        errors["renewalDate"] = "Enter a renewal date or an end date"
        errors["endDate"] = "Enter an end date or a renewal date"
    if start_date and renewal_date and renewal_date < start_date:
        errors["renewalDate"] = "Renewal date must not be before the start date"
    if start_date and end_date and end_date < start_date:
        errors["endDate"] = "End date must not be before the start date"
    return errors


def _text(value: Any) -> str:
    return str(getattr(value, "value", value))


def compute_corrections(
    current: Mapping[str, Any], extracted: Mapping[str, str]
) -> list[tuple[str, str | None, str | None]]:
    """(field, extracted, corrected) for parsed values the user changed."""
    out: list[tuple[str, str | None, str | None]] = []
    for name in EDITABLE_FIELDS:
        if name not in extracted:
            continue
        value = current.get(name)
        corrected = None if value is None else _text(value)
        if corrected != extracted[name]:
            out.append((name, extracted[name], corrected))
    return out
