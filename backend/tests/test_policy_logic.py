import uuid
from datetime import date
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from saan.api.policy_logic import compute_corrections, validate_for_confirm
from saan.api.schemas import PolicyOut, PolicyPatch
from saan.extract.base import ExtractedField, ExtractionResult
from saan.jobs.mapping import draft_policy_values
from saan.models import Frequency, PolicyStatus, PolicyType

OK = {
    "provider": "Acme",
    "start_date": date(2026, 1, 1),
    "renewal_date": date(2027, 1, 1),
    "end_date": None,
    "premium_pence": 1000,
}


def test_confirm_valid() -> None:
    assert validate_for_confirm(**OK) == {}


@pytest.mark.parametrize(
    ("override", "key"),
    [
        ({"provider": "  "}, "provider"),
        ({"start_date": None}, "startDate"),
        ({"renewal_date": None}, "renewalDate"),
        ({"provider": "your"}, "provider"),
        ({"provider": "The"}, "provider"),
        ({"premium_pence": None}, "premiumPence"),
        ({"end_date": date(2025, 12, 31)}, "endDate"),
        ({"renewal_date": date(2025, 12, 31)}, "renewalDate"),
        ({"premium_pence": -1}, "premiumPence"),
    ],
)
def test_confirm_errors(override: dict[str, object], key: str) -> None:
    assert key in validate_for_confirm(**{**OK, **override})  # type: ignore[arg-type]


def test_end_date_alone_satisfies_term_policy() -> None:
    assert validate_for_confirm(**{**OK, "renewal_date": None, "end_date": date(2046, 1, 1)}) == {}  # type: ignore[arg-type]


def test_neither_renewal_nor_end_date_flags_both() -> None:
    errs = validate_for_confirm(**{**OK, "renewal_date": None})  # type: ignore[arg-type]
    assert {"renewalDate", "endDate"} <= set(errs)


def test_renewal_equal_to_start_ok() -> None:
    assert validate_for_confirm(**{**OK, "renewal_date": OK["start_date"]}) == {}  # type: ignore[arg-type]


def test_corrections_only_changed_parsed_values() -> None:
    current = {
        "provider": "Acme Ltd",
        "premium_pence": 1000,
        "end_date": date(2046, 1, 1),
        "type": PolicyType.car,
        "start_date": date(2026, 1, 1),
        "excess_pence": 5000,
    }
    extracted = {
        "provider": "Acme",
        "premium_pence": "1000",
        "end_date": "2045-01-01",
        "type": "car",
        "start_date": "2026-01-02",
    }
    assert compute_corrections(current, extracted) == [
        ("provider", "Acme", "Acme Ltd"),
        ("start_date", "2026-01-02", "2026-01-01"),
        ("end_date", "2045-01-01", "2046-01-01"),
    ]


def test_policy_out_camel_case() -> None:
    p = SimpleNamespace(
        id=uuid.uuid7(),
        document_id=uuid.uuid7(),
        type=PolicyType.car,
        provider="Acme",
        policy_number="P1",
        insured_item="Car",
        premium_pence=1234,
        frequency=Frequency.monthly,
        start_date=date(2026, 1, 1),
        renewal_date=None,
        end_date=None,
        excess_pence=None,
        status=PolicyStatus.draft,
    )
    out = PolicyOut.from_model(p, {"policy_number": 0.9, "premium_pence": 0.5})  # type: ignore[arg-type]
    d = out.model_dump(mode="json", by_alias=True)
    assert d["policyNumber"] == "P1"
    assert d["premiumPence"] == 1234
    assert d["startDate"] == "2026-01-01"
    assert d["renewalDate"] is None
    assert d["endDate"] is None
    assert d["confidence"] == {"policyNumber": 0.9, "premiumPence": 0.5}
    assert "documentId" in d


def test_patch_accepts_camel_and_tracks_set_fields() -> None:
    patch = PolicyPatch.model_validate({"premiumPence": 5, "excessPence": None})
    assert patch.updates() == {"premium_pence": 5, "excess_pence": None}


@pytest.mark.parametrize("body", [{"provider": None}, {"premiumPence": -1}, {"type": "boat"}])
def test_patch_rejects_invalid(body: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        PolicyPatch.model_validate(body)


def _result(*fields: tuple[str, str, float]) -> ExtractionResult:
    return ExtractionResult("rules", "1", [ExtractedField(n, v, c) for n, v, c in fields])


def test_mapping_full() -> None:
    v = draft_policy_values(
        _result(
            ("type", "home", 0.9),
            ("provider", "Acme", 0.9),
            ("policy_number", "AB-1", 0.8),
            ("insured_item", "1 High St", 0.7),
            ("premium_pence", "4550", 0.9),
            ("frequency", "monthly", 0.9),
            ("start_date", "2026-02-01", 0.9),
            ("renewal_date", "2027-02-01", 0.9),
            ("end_date", "2046-02-01", 0.9),
            ("excess_pence", "25000", 0.6),
        )
    )
    assert v == {
        "type": PolicyType.home,
        "provider": "Acme",
        "policy_number": "AB-1",
        "insured_item": "1 High St",
        "premium_pence": 4550,
        "frequency": Frequency.monthly,
        "start_date": date(2026, 2, 1),
        "renewal_date": date(2027, 2, 1),
        "end_date": date(2046, 2, 1),
        "excess_pence": 25000,
    }


def test_mapping_defaults_and_bad_values() -> None:
    assert draft_policy_values(_result()) == {
        "type": PolicyType.other,
        "provider": "",
        "policy_number": "",
        "insured_item": "",
        "premium_pence": None,
        "frequency": Frequency.annual,
        "start_date": None,
        "renewal_date": None,
        "end_date": None,
        "excess_pence": None,
    }
    v = draft_policy_values(
        _result(("type", "boat", 1), ("premium_pence", "abc", 1), ("start_date", "x", 1))
    )
    assert v["type"] == PolicyType.other
    assert v["premium_pence"] is None
    assert v["start_date"] is None


def test_mapping_prefers_highest_confidence() -> None:
    v = draft_policy_values(_result(("provider", "Low", 0.2), ("provider", "High", 0.9)))
    assert v["provider"] == "High"


def test_user_error_messages_never_leak_raw_text() -> None:
    from saan.extract.errors import EncryptedPdfError, InvalidPdfError, PdfTooLongError
    from saan.jobs.mapping import user_error_message

    assert "password" in user_error_message(EncryptedPdfError("secret detail"))
    assert "pages" in user_error_message(PdfTooLongError("x"))
    assert "readable" in user_error_message(InvalidPdfError("x"))
    assert user_error_message(ValueError("/srv/secret/path")) == "Processing failed"


def test_policy_out_sources_camel_case() -> None:
    p = SimpleNamespace(
        id=uuid.uuid7(), document_id=None, type=PolicyType.life, provider="A", policy_number="",
        insured_item="", premium_pence=None, frequency=Frequency.monthly, start_date=None,
        renewal_date=None, end_date=None, excess_pence=None, status=PolicyStatus.draft,
    )  # fmt: skip
    out = PolicyOut.from_model(
        p, {}, {"policy_number": (2, "Policy no. X1"), "end_date": (None, None)}
    )  # type: ignore[arg-type]
    d = out.model_dump(mode="json", by_alias=True)
    assert d["sources"] == {
        "policyNumber": {"page": 2, "snippet": "Policy no. X1"},
        "endDate": {"page": None, "snippet": None},
    }


def test_new_policy_types_accepted() -> None:
    assert PolicyPatch.model_validate({"type": "critical_illness"}).updates()["type"]
    assert PolicyPatch.model_validate({"type": "income_protection"}).updates()["type"]
