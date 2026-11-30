# Development

## Setup

Python 3.12 (CI and Docker use 3.12).

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --reload --port 8000
```

`APP_ENV` defaults to `development`: a fixed fallback secret is used if `APP_SECRET` is unset
(with a warning) so PINs keep working across restarts, and `CORS_ORIGINS=*` is tolerated.

If your `.env` contains `DATABASE_URL`, the local server writes to that database. To work against
a local file instead, run with `BOLILEDGER_USE_SQLITE=1` (and optionally `SQLITE_PATH=...`).
`BOLILEDGER_DISABLE_AI=1` switches off all cloud calls.

## Checks before a pull request

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\ruff.exe check backend tests --select E9,F
node --check frontend/app.js
```

## Rules for this codebase

* Money is computed only in `backend/settlement.py`, in `Decimal`, rounding each line to the paisa
  (ROUND_HALF_UP). Do not compute amounts in the frontend or from model output.
* Every write to a lot goes through `main._write_lot` so state and settlement stay derived from
  stored values. Do not `UPDATE lots SET state=...` anywhere else (finalize is the one exception and
  it guards on the current state).
* A value that came from speech or a model must pass `nlp_engine.rate_anomaly` /
  `apply_safety_gates` before it can be billed.
* Every query filters by `mandi_id`.
* The frontend renders server data with `escapeHtml` or `textContent` and never uses inline event
  handlers (the page's Content-Security-Policy blocks them).
* A bug fix comes with a regression test.

## Layout

```
backend/    FastAPI app and domain logic
frontend/   index.html, app.js, styles.css (no build step)
tests/      pytest suites; conftest.py isolates every run
docs/       documentation and screenshots
```
