# Testing

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

`tests/conftest.py` runs before any backend import and gives every session a throwaway SQLite
file, sets `BOLILEDGER_DISABLE_AI=1`, ignores any `DATABASE_URL` from `.env` and forces
`APP_ENV=development`. Tests cannot touch a real database or call a paid API.

| File | What it proves |
|---|---|
| `test_settlement.py` | Settlement figures against values computed by hand (in the comments): standard lot, GST off, custom fees, exact half-paisa rounding, fractional weight and rate, ₹100-crore amounts, zero cases, invalid inputs, Tally balance, voucher date, XML escaping, receipt text. |
| `test_nlp.py` | Spoken numbers in Hindi/Hinglish/Marathi/Tamil/Tanglish, ordinary words left alone, whole-word intent detection, rate band gate, confirmation targeting, unknown lot handling. |
| `test_ledger_integrity.py` | One regression test per audit defect: finalize blocked while flagged, finalized lots immutable on every write path, receipt never recomputes, record/receipt/CSV/Tally/summary agree, settlement follows corrections, voice confirmation routing, manual edits re-checked, validation errors. |
| `test_isolation_security.py` | Cross-workspace access on 12 routes, body/query workspace mismatch, locked workspaces leak nothing, no auto-creation on read, SQL-injection strings stored as data, header-only tokens, PIN change invalidates tokens, PIN throttle, production config refusal, security headers, upload limits, CSV formula injection. |
| `test_ai_validation.py` | Wispr Flow request matches the documented schema (registry as `dictionary_context`, app, textbox fields, languages, Bearer auth) and its transcript is still gated; Wispr failure writes nothing. Mocked Gemini: unregistered buyer flagged despite model confidence, alias crop still band-checked, unknown crop flagged, string numbers coerced, invented lot refused, malformed output falls back to local parser, outage fallback, ambiguous confirm, API key sent in header. |
| `test_demo_script.py` | The exact hackathon demo sequence. |
| `test_boliledger.py` | The original end-to-end suite (unchanged except the CSV token now goes in a header). |

## Last recorded run

| | |
|---|---|
| Date | 2026-11-30 |
| Command | `python -m pytest -p no:cacheprovider -q` |
| Environment | Windows 11, Python 3.12.10, fresh venv from `requirements-dev.txt` |
| Result | **160 collected, 160 passed, 0 failed, 0 skipped** (also run from a clean copy without `.env` or a local database) |
| Warnings | 1 — `StarletteDeprecationWarning` from FastAPI's `TestClient` import (test-only) |
| Lint | `ruff check backend tests --select E9,F` — clean |
| Frontend | `node --check frontend/app.js` — clean |

A manual browser pass on 2026-11-30 covered the typed demo flow (Boli → flag → confirm → Tulai →
finalize → receipt reopen → Tally export) at desktop size and at 375 px, Tamil rendering, and the
console (no errors under the Content-Security-Policy).

Live Wispr check (needs `WISPR_API_KEY`): `python scripts/wispr_smoke_test.py recording.wav [lang]`.

**Not verified at all:** microphone capture and WAV upload, browser speech recognition, real
Gemini/Wispr/Sarvam calls, PostgreSQL (tests run on SQLite only), and the offline queue's replay
in a real browser.
