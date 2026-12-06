from datetime import date
from pathlib import Path

import pytest

from saan.extract.pipeline import extract_pdf
from saan.jobs.mapping import draft_policy_values
from saan.models import Frequency, PolicyType

CASES = {
    "motor_pdf": (
        PolicyType.car,
        "Quillfeather Motor Insurance Ltd",
        3601,
        Frequency.monthly,
        date(2026, 2, 1),
        date(2027, 2, 1),
    ),
    "home_pdf": (
        PolicyType.home,
        "Tarnbrook Home Assurance Limited",
        123450,
        Frequency.annual,
        date(2026, 3, 3),
        date(2027, 3, 3),
    ),
    "pet_pdf": (
        PolicyType.pet,
        "Pawprint Mutual",
        1250,
        Frequency.monthly,
        date(2026, 6, 15),
        date(2027, 6, 14),
    ),
    "travel_pdf": (
        PolicyType.travel,
        "Northgate Travel Underwriters Ltd",
        8900,
        Frequency.annual,
        date(2026, 1, 10),
        date(2027, 1, 10),
    ),
}


@pytest.mark.parametrize("fixture", CASES)
def test_pdf_to_draft_policy(fixture: str, request: pytest.FixtureRequest) -> None:
    pdf: Path = request.getfixturevalue(fixture)
    typ, provider, premium, freq, start, renewal = CASES[fixture]
    result = extract_pdf(pdf).result
    for f in result.fields:  # canonical string formats
        if f.name.endswith("_pence"):
            assert f.value.isdigit()
        if f.name.endswith("_date"):
            date.fromisoformat(f.value)
    v = draft_policy_values(result)
    assert v["type"] is typ
    assert v["provider"] == provider
    assert isinstance(v["premium_pence"], int)
    assert v["premium_pence"] == premium
    assert v["frequency"] is freq
    assert (v["start_date"], v["renewal_date"]) == (start, renewal)
    assert v["policy_number"]


def test_life_to_draft_policy(life_term_pdf: Path) -> None:
    result = extract_pdf(life_term_pdf).result
    v = draft_policy_values(result)
    assert v["type"] is PolicyType.life
    assert v["provider"] == "Larkfield Assurance"
    assert v["premium_pence"] == 2340
    assert v["frequency"] is Frequency.monthly
    assert v["start_date"] == date(2024, 3, 15)
    assert v["renewal_date"] is None
    assert {f.name: f.value for f in result.fields}["end_date"] == "2049-03-14"
    assert v["end_date"] == date(2049, 3, 14)


@pytest.mark.ocr
def test_scanned_to_draft_policy(scanned_pdf: Path) -> None:
    v = draft_policy_values(extract_pdf(scanned_pdf).result)
    assert v["type"] is PolicyType.car
    assert v["premium_pence"] == 61240
    assert v["renewal_date"] == date(2027, 4, 5)


@pytest.mark.parametrize(
    ("fixture", "typ", "premium"),
    [
        ("cic_pdf", PolicyType.critical_illness, 3160),
        ("ip_pdf", PolicyType.income_protection, 4275),
        ("combined_pdf", PolicyType.life, 5820),
    ],
)
def test_protection_to_draft_policy(
    fixture: str, typ: PolicyType, premium: int, request: pytest.FixtureRequest
) -> None:
    v = draft_policy_values(extract_pdf(request.getfixturevalue(fixture)).result)
    assert v["type"] is typ
    assert v["premium_pence"] == premium
    assert v["frequency"] is Frequency.monthly
    assert v["renewal_date"] is None
    assert v["end_date"] is not None
