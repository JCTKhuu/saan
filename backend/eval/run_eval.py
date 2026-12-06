"""Run the extraction pipeline over eval/docs/*.pdf and score against *.expected.json.

Usage: uv run python eval/run_eval.py [--docs DIR] [--verbose]
"""

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

from saan.extract.errors import ExtractionError
from saan.extract.pipeline import extract_pdf

FIELDS = [
    "type",
    "provider",
    "policy_number",
    "insured_item",
    "premium_pence",
    "frequency",
    "start_date",
    "renewal_date",
    "excess_pence",
]
TARGET = 0.80


def norm(name: str, value: object) -> str:
    s = str(value).strip()
    if name in ("provider", "insured_item", "policy_number"):
        return " ".join(s.lower().split())
    return s.lower()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--docs", type=Path, default=Path(__file__).parent / "docs")
    ap.add_argument("--verbose", "-v", action="store_true", help="show every mismatch")
    args = ap.parse_args()

    pdfs = sorted(args.docs.glob("*.pdf"))
    scored = [p for p in pdfs if p.with_suffix(".expected.json").exists()]
    if not scored:
        print(f"No PDFs with .expected.json in {args.docs}. See eval/README.md.")
        return 1

    correct: dict[str, int] = defaultdict(int)
    total: dict[str, int] = defaultdict(int)
    for pdf in scored:
        expected = json.loads(pdf.with_suffix(".expected.json").read_text())
        try:
            got = {f.name: f.value for f in extract_pdf(pdf).result.fields}
        except ExtractionError as exc:
            print(f"{pdf.name}: FAILED ({type(exc).__name__}: {exc})")
            got = {}
        misses = []
        for name in FIELDS:
            if name not in expected:
                continue
            total[name] += 1
            if name in got and norm(name, got[name]) == norm(name, expected[name]):
                correct[name] += 1
            else:
                misses.append(f"{name}: expected {expected[name]!r}, got {got.get(name)!r}")
        if args.verbose or misses:
            print(f"{pdf.name}: {len(misses)} miss(es)")
            for m in misses:
                print(f"  - {m}")

    print(f"\n{'field':<15} {'correct':>8} {'total':>6} {'acc':>7}")
    for name in FIELDS:
        if total[name]:
            acc = correct[name] / total[name]
            print(f"{name:<15} {correct[name]:>8} {total[name]:>6} {acc:>7.0%}")
    n_ok, n_all = sum(correct.values()), sum(total.values())
    overall = n_ok / n_all if n_all else 0.0
    status = "PASS" if overall >= TARGET else "BELOW TARGET"
    print(f"\nOverall: {n_ok}/{n_all} = {overall:.0%} (target {TARGET:.0%}) {status}")
    return 0 if overall >= TARGET else 1


if __name__ == "__main__":
    sys.exit(main())
