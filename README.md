# DataOps Sentinel — Week 1 starter

Only synthetic input generation is supplied. Build the product yourself using the handbook. Python 3.11/3.12 recommended. Run from this folder:

```powershell
python generate_data.py --rows 10000 --scenario clean
python generate_data.py --rows 10000 --scenario duplicate
python -m unittest discover -s tests -v
```

Each scenario lives in `data/raw/<scenario>/`. Re-running replaces that scenario's fixtures. All monetary amounts are integer paise. Clean: 10,000 orders, payments and shipments each. Duplicate: 10,050 payment rows, 10,000 distinct payment IDs. Missing: 9,950 payments. Late: 50 payments dated Dec 8, outside the Dec 1–7 reporting window. Schema: `amount_paise` renamed `payment_amount` in payments. Negative: one negative payment. These scenarios are intentionally simple; add richer scenarios yourself.

Do not commit generated files, secrets, personal or employer data. This is not a completed project.
