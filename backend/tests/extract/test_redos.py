import time

import pytest

from saan.extract.extractors.rules import RulesExtractor
from saan.extract.normalise import find_dates, find_money_pence

N = 100_000
LABELS = [
    "start date", "renewal date", "period of insurance", "policy number", "policy ref",
    "insurer", "underwritten by", "vehicle", "property address", "pet name", "device",
    "payment frequency", "total annual premium", "excess", "12 monthly instalments of",
    "monthly premium", "premium", "reference", "End date", "Expiry date", "Policy term",
    "Your Larkfield Personal Protection", "Premium type", "Monthly premium for",
    "Level Life Cover", "Critical illness cover", "Sum assured", "Sum assured £",
    "Larkfield Assurance Limited is authorised by", "Registered in England",
    "Main cover provided", "Monthly benefit", "Deferred period", "Life and Critical Illness",
    "Level Life and Critical Illness Cover with", "Income protection", "Benefit period",
]  # fmt: skip
FILLERS = [
    "Aa " * 4,
    "Larkfield ",
    "Assurance Limited ",
    "Your Foo ",
    " ",
    "\t",
    ":",
    " : ",
    "-",
    "\n",
    "1",
    "£",
    "£ ",
    "1/",
    "A",
    "A&",
    "Aa ",
]


@pytest.mark.parametrize("filler", FILLERS)
def test_hostile_inputs_are_fast(filler: str) -> None:
    ex = RulesExtractor()
    pages = [f"{label}{filler * N}" for label in LABELS]  # each page is capped at 50k
    pages.append("\n".join(f"{label}{filler * 200}" for label in LABELS) * 20)
    for page in pages:
        t = time.perf_counter()
        ex.extract_pages([page])
        assert time.perf_counter() - t < 0.5


def test_footer_shaped_runs_are_fast() -> None:
    ex = RulesExtractor()
    for text in [
        "Larkfield Assurance Limited is authorised by " * 3000,
        "Foo " * 20_000 + "Assurance Limited",
        "Foo Bar " * 20_000 + "Insurance Ltd, authorised by",
        "Your " + "Foo " * 20_000,
    ]:
        t = time.perf_counter()
        ex.extract(text)
        assert time.perf_counter() - t < 0.5


def test_unsanitised_label_runs_are_fast() -> None:
    ex = RulesExtractor()
    for text in ["start date" + " " * N, "£" * N, "£" + "1" * N, "1/" * N, "Aa " * N + "Insurance"]:
        t = time.perf_counter()
        ex.extract(text)
        find_dates(text)
        find_money_pence(text)
        assert time.perf_counter() - t < 0.5
