# BoliLedger — notes for contributors and coding assistants

Read `docs/ARCHITECTURE.md` first. These invariants protect farmers' money; do not weaken them.

1. Money is computed only in `backend/settlement.py`, in `Decimal`, each line rounded to the paisa
   with ROUND_HALF_UP. Never compute or round amounts in JavaScript or from model output.
2. Every lot write goes through `_write_lot` in `backend/main.py`; state and settlement are derived,
   never set by hand. FINALIZED lots are immutable; receipts and Tally XML read stored figures.
3. Values from speech or Gemini pass `nlp_engine.apply_safety_gates` / `rate_anomaly` before they
   can be billed. A bare "yes" never chooses between two rates.
4. Every query filters on `mandi_id`; workspace tokens travel only in the `X-Mandi-Token` header.
5. No inline event handlers or unescaped `innerHTML` in the frontend (CSP blocks inline handlers).
6. Changing a formula needs a test with hand-worked expected values (`tests/test_settlement.py`).
   Never change expected values just to make a test pass.

Commands:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\ruff.exe check backend tests --select E9,F
node --check frontend/app.js
```

Tests isolate themselves (`tests/conftest.py`); never point them at a real `DATABASE_URL`.
