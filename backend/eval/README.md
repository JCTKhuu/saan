# Extraction eval

Measures the extraction pipeline against real documents. `docs/` is gitignored; do not commit real PDFs.

1. Put PDFs in `backend/eval/docs/`, each with a sibling `<name>.expected.json`:

   ```json
   {
     "type": "car",
     "provider": "Example Insurance Ltd",
     "policy_number": "AB-123456",
     "insured_item": "Ford Fiesta (AB12 CDE)",
     "premium_pence": "43210",
     "frequency": "annual",
     "start_date": "2026-02-01",
     "renewal_date": "2027-01-31",
     "excess_pence": "25000"
   }
   ```

   Omit keys you do not want scored. Values are strings (ISO dates, integer pence). Text fields compare case- and whitespace-insensitively.

2. Run from `backend/`:

   ```
   uv run python eval/run_eval.py [-v] [--docs DIR]
   ```

Prints per-field and overall accuracy. Target: 80% of scored fields; exit code is 1 below target or when no docs are found.
