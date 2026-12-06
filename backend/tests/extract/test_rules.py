from pathlib import Path

import pdfplumber
import pytest

from saan.extract.base import ExtractionResult
from saan.extract.extractors.rules import RulesExtractor


def fields(result: ExtractionResult) -> dict[str, tuple[str, float]]:
    return {f.name: (f.value, f.confidence) for f in result.fields}


def run(pdf: Path) -> ExtractionResult:
    with pdfplumber.open(pdf) as p:
        pages = [pg.extract_text() or "" for pg in p.pages]
    return RulesExtractor().extract_pages(pages)


def test_identity() -> None:
    e = RulesExtractor()
    assert (e.name, e.version) == ("rules", "1")
    assert e.extract("").fields == []


def test_motor(motor_pdf: Path) -> None:
    f = fields(run(motor_pdf))
    assert f["type"][0] == "car"
    assert f["provider"][0] == "Quillfeather Motor Insurance Ltd"
    assert f["policy_number"][0] == "QM-7731-20"
    assert f["insured_item"][0] == "Ford Fiesta 1.0 (AB12 CDE)"
    assert f["start_date"][0] == "2026-02-01"
    assert f["renewal_date"][0] == "2027-02-01"
    assert f["frequency"][0] == "monthly"
    assert f["premium_pence"][0] == "3601"  # instalment; x12 matches the annual total
    assert f["excess_pence"][0] == "35000"  # compulsory + voluntary
    assert f["premium_pence"][1] >= 0.9
    assert f["start_date"][1] >= 0.85


def test_home(home_pdf: Path) -> None:
    f = fields(run(home_pdf))
    assert f["type"][0] == "home"
    assert f["provider"][0] == "Tarnbrook Home Assurance Limited"
    assert f["policy_number"][0] == "HB88-2201-X"
    assert f["insured_item"][0].startswith("14 Elm Row")
    assert f["start_date"][0] == "2026-03-03"
    assert f["renewal_date"][0] == "2027-03-03"
    assert f["premium_pence"][0] == "123450"
    assert f["frequency"][0] == "annual"
    assert f["excess_pence"][0] == "35000"


def test_pet(pet_pdf: Path) -> None:
    f = fields(run(pet_pdf))
    assert f["type"][0] == "pet"
    assert f["provider"][0] == "Pawprint Mutual"
    assert f["policy_number"][0] == "PP5521907"
    assert f["insured_item"][0] == "Biscuit"
    assert f["start_date"][0] == "2026-06-15"
    assert f["renewal_date"][0] == "2027-06-14"
    assert (f["premium_pence"][0], f["frequency"][0]) == ("1250", "monthly")
    assert f["excess_pence"][0] == "7500"


def test_travel_multipage(travel_pdf: Path) -> None:
    result = run(travel_pdf)
    f = fields(result)
    pages = {x.name: x.page for x in result.fields}
    assert f["type"][0] == "travel"
    assert f["provider"][0] == "Northgate Travel Underwriters Ltd"
    assert f["policy_number"][0] == "NT-2026-0091"
    assert f["start_date"][0] == "2026-01-10"
    assert f["renewal_date"][0] == "2027-01-10"
    assert f["premium_pence"][0] == "8900"
    assert f["excess_pence"][0] == "5000"
    assert pages["policy_number"] == 1
    assert pages["premium_pence"] == 2
    # Weaker evidence: renewal inferred from period end, premium from "Total premium".
    assert f["renewal_date"][1] < f["start_date"][1]
    assert f["premium_pence"][1] < 0.8


def test_sparse_has_only_low_confidence_fields(sparse_pdf: Path, motor_pdf: Path) -> None:
    f = fields(run(sparse_pdf))
    assert set(f) == {"premium_pence", "provider"}  # nothing guessed
    assert f["provider"][1] < 0.7
    assert f["premium_pence"][1] <= 0.5
    assert f["premium_pence"][1] < fields(run(motor_pdf))["premium_pence"][1]


def test_snippets_and_pages_present(motor_pdf: Path) -> None:
    for x in run(motor_pdf).fields:
        assert x.page == 1
        assert x.snippet


def test_type_confidence_lower_when_ambiguous() -> None:
    e = RulesExtractor()
    clear = fields(e.extract("Motor insurance. Car insurance schedule. Vehicle details."))
    weak = fields(e.extract("Your trip and your vehicle"))
    assert clear["type"][1] > weak["type"][1]


def test_buildings_and_contents_is_home() -> None:
    f = fields(RulesExtractor().extract("Buildings and contents insurance"))
    assert f["type"][0] == "home"
    assert fields(RulesExtractor().extract("Contents insurance schedule"))["type"][0] == "contents"


def test_gadget_and_life_types() -> None:
    e = RulesExtractor()
    assert fields(e.extract("Mobile phone insurance"))["type"][0] == "gadget"
    assert fields(e.extract("Life cover - sum assured"))["type"][0] == "life"


def test_renewal_before_start_lowers_confidence() -> None:
    e = RulesExtractor()
    good = fields(e.extract("Start date: 01/02/2026\nRenewal date: 01/02/2027"))
    bad = fields(e.extract("Start date: 01/02/2026\nRenewal date: 01/02/2025"))
    assert bad["renewal_date"][1] < 0.5 < good["renewal_date"][1]
    assert bad["start_date"][1] < good["start_date"][1]


def test_non_annual_term_lowers_confidence() -> None:
    e = RulesExtractor()
    short = fields(e.extract("Start date: 01/02/2026\nRenewal date: 01/05/2026"))
    assert short["renewal_date"][1] < 0.9


def test_instalments_inconsistent_with_annual_lowers_confidence() -> None:
    e = RulesExtractor()
    ok = fields(e.extract("Total annual premium £120.00\n12 monthly instalments of £10.00"))
    bad = fields(e.extract("Total annual premium £900.00\n12 monthly instalments of £10.00"))
    assert bad["premium_pence"][1] < ok["premium_pence"][1]


def test_invalid_date_not_extracted() -> None:
    f = fields(RulesExtractor().extract("Renewal date: 31/02/2027"))
    assert "renewal_date" not in f


def test_period_with_text_dates_and_commas() -> None:
    f = fields(
        RulesExtractor().extract(
            "Period of cover: 1 February 2026 to 31 January 2027\n"
            "Annual premium £2,100.00\nPolicy ref: AZ-99-17"
        )
    )
    assert f["start_date"][0] == "2026-02-01"
    assert f["renewal_date"][0] == "2027-02-01"
    assert f["premium_pence"][0] == "210000"
    assert f["policy_number"][0] == "AZ-99-17"


def test_policy_number_needs_digit() -> None:
    assert "policy_number" not in fields(RulesExtractor().extract("Policy number: pending"))


def test_life_term(life_term_pdf: Path) -> None:
    f = fields(run(life_term_pdf))
    assert f["type"][0] == "life"
    assert f["provider"][0] == "Larkfield Assurance"
    assert f["provider"][1] >= 0.9  # footer, agreeing with header brand
    assert f["policy_number"][0] == "LF00765432B"
    assert f["insured_item"][0] == "Level Life Cover, £185,000 sum assured"
    assert (f["premium_pence"][0], f["frequency"][0]) == ("2340", "monthly")  # total, not 2550
    assert f["start_date"][0] == "2024-03-15"
    assert f["end_date"][0] == "2049-03-14"
    assert f["policy_term_years"][0] == "25"
    assert "renewal_date" not in f
    assert "excess_pence" not in f


@pytest.mark.parametrize(
    "text",
    [
        "cover provided by your policy.",
        "Insurer: your",
        "Underwritten by the company",
        "Insurer: lowercase only",
    ],
)
def test_provider_rejects_pronouns_and_lowercase(text: str) -> None:
    assert "provider" not in fields(RulesExtractor().extract(text))


def test_header_only_provider_is_weak() -> None:
    f = fields(RulesExtractor().extract("Your Larkfield Personal Protection\nPolicy Schedule"))
    assert f["provider"][0] == "Larkfield"
    assert f["provider"][1] < 0.7


def test_footer_strips_corporate_suffix() -> None:
    f = fields(RulesExtractor().extract("Foo Bar Insurance plc is authorised by the PRA."))
    assert f["provider"][0] == "Foo Bar Insurance"


def test_discount_amounts_ignored() -> None:
    f = fields(RulesExtractor().extract("Premium includes a £3.15 discount"))
    assert "premium_pence" not in f


def test_long_term_does_not_emit_renewal() -> None:
    f = fields(RulesExtractor().extract("Start date 01/02/2026\nEnd date 01/02/2036"))
    assert "renewal_date" not in f
    assert f["end_date"][0] == "2036-02-01"


def test_annual_end_date_still_renewal_and_end_date() -> None:
    f = fields(RulesExtractor().extract("Start date 01/02/2026\nExpiry date 31/01/2027"))
    assert f["renewal_date"][0] == "2027-01-31"
    assert f["end_date"][0] == "2027-01-31"


def test_weak_matches_never_high_confidence() -> None:
    f = fields(RulesExtractor().extract("Vehicle vehicle vehicle vehicle vehicle vehicle vehicle"))
    assert f["type"][1] < 0.7


def test_critical_illness(cic_pdf: Path) -> None:
    f = fields(run(cic_pdf))
    assert f["type"][0] == "critical_illness"
    assert f["insured_item"][0] == "Critical Illness Cover, £75,000 sum assured"
    assert f["end_date"][0] == "2044-05-31"
    assert (f["premium_pence"][0], f["frequency"][0]) == ("3160", "monthly")
    assert f["provider"][0] == "Brindlewick Assurance"
    assert "renewal_date" not in f


def test_income_protection(ip_pdf: Path) -> None:
    f = fields(run(ip_pdf))
    assert f["type"][0] == "income_protection"
    assert (
        f["insured_item"][0] == "Income Protection, £1,850/month benefit, 13-week deferred period"
    )
    assert f["end_date"][0] == "2050-01-09"
    assert (f["premium_pence"][0], f["frequency"][0]) == ("4275", "monthly")  # not the benefit
    assert "renewal_date" not in f


def test_combined_life_and_cic_is_life(combined_pdf: Path) -> None:
    f = fields(run(combined_pdf))
    assert f["type"][0] == "life"
    assert f["insured_item"][0] == "Level Life & Critical Illness Cover, £150,000"
    assert f["end_date"][0] == "2055-02-19"
    assert f["premium_pence"][0] == "5820"
    assert "renewal_date" not in f


def test_cic_main_cover_with_life_mention() -> None:
    text = "Main cover provided\nCritical Illness Cover\nLife cover is not included."
    assert fields(RulesExtractor().extract(text))["type"][0] == "critical_illness"


@pytest.mark.parametrize(
    ("text", "typ"),
    [
        ("Specified illness cover schedule", "critical_illness"),
        ("CIC policy", "critical_illness"),
        ("Replacement income plan, deferred period 4 weeks", "income_protection"),
        ("IP cover schedule", "income_protection"),
    ],
)
def test_new_type_keywords(text: str, typ: str) -> None:
    assert fields(RulesExtractor().extract(text))["type"][0] == typ
