from datetime import date

import pytest

from saan.extract.normalise import find_dates, find_money_pence, parse_date, parse_money_pence


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("01/02/2026", date(2026, 2, 1)),
        ("1/2/2026", date(2026, 2, 1)),
        ("3 March 2026", date(2026, 3, 3)),
        ("3rd Mar 2026", date(2026, 3, 3)),
        ("29 February 2028", date(2028, 2, 29)),
        ("15 Sept. 2026", date(2026, 9, 15)),
        ("15.06.26", date(2026, 6, 15)),
        ("15-06-26", date(2026, 6, 15)),
        ("renews on 31-12-2026.", date(2026, 12, 31)),
    ],
)
def test_parse_date(text: str, expected: date) -> None:
    assert parse_date(text) == expected


@pytest.mark.parametrize(
    "text", ["31/02/2026", "29 February 2027", "32/01/2026", "13/13/2026", "no date", "2026"]
)
def test_parse_date_invalid(text: str) -> None:
    assert parse_date(text) is None


def test_find_dates_skips_invalid_keeps_order() -> None:
    assert find_dates("31/02/2026 then 01/03/2026 to 2 April 2026") == [
        date(2026, 3, 1),
        date(2026, 4, 2),
    ]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("£432.10", 43210),
        ("£1,234.50", 123450),
        ("£ 12", 1200),
        ("£12.5", 1250),
        ("£0", 0),
        ("£250", 25000),
        ("£1,000,000.00", 100000000),
        ("Total £36.01 per month", 3601),
    ],
)
def test_parse_money(text: str, expected: int) -> None:
    assert parse_money_pence(text) == expected


@pytest.mark.parametrize("text", ["", "12.50", "$12", "no money"])
def test_parse_money_none(text: str) -> None:
    assert parse_money_pence(text) is None


def test_find_money_multiple() -> None:
    assert find_money_pence("£1.00 and £2,000") == [100, 200000]
