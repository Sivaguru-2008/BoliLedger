# BoliLedger

Voice-first auction (*boli*) and weighment (*tulai*) ledger for Indian agricultural markets (APMC mandis).
An operator speaks or types what is called out on the auction floor — in Hindi, Hinglish, Marathi,
Tamil, Tanglish or English — and BoliLedger records it against the right lot, refuses to save
implausible prices silently, and produces the farmer's receipt (*Kisan / Vivasayi Patti*) and a
Tally Prime voucher with deterministic fee and GST arithmetic.

![Dashboard and safety gate](docs/screenshots/02_dashboard_and_safety_gate.jpg)

## The problem

In a mandi, lot numbers, buyers and rates are shouted in a noisy yard and written up later.
A slip like ₹22,000 instead of ₹2,200 per quintal, or the right rate on the wrong lot, goes
straight into a farmer's payout. Commission agents also re-key the same numbers into receipts
and accounting software.

**Users:** commission agents (*aadatiyas*), their clerks and weighbridge staff.

## What it does

| | |
|---|---|
| Voice / text entry | Boli ("Lot 14, Ramesh, gehu, baais sau chalis rupaye, Gupta Traders") and Tulai ("Lot 14, 42 bags, 21 quintal 35 kilo, 2 kilo cut") in six language styles. Spoken numbers are parsed deterministically (`teis sau pachas` → 2350, `बावीसशे चाळीस` → 2240, `இரண்டாயிரத்து இருநூற்று நாற்பது` → 2240). |
| Registry grounding | Names are matched against the mandi's own farmers, buyers and crops (phonetic + fuzzy, Latin and Tamil script). |
| Safety gate | A rate outside the crop's modal band ±20 %, a crop not in the registry, an unmatched buyer, a missing weight or a cut larger than the weight puts the lot in **Needs Price Check**. Nothing is billed until a person confirms. Decimal slips get a suggested correction (22000 → 2200); no other value is invented. |
| Lot cross-check | If the farmer or crop you say contradicts the lot's gate entry, nothing is saved — the lot number was probably misheard. |
| Settlement | Decimal arithmetic, paisa rounding half-up: gross value (0 % GST), APMC fee and RDF cess, aadat with optional 5 % GST, hamali and tulai per bag. |
| Finalize | Locks the lot. Finalized lots cannot be edited, re-settled, split or deleted. |
| Outputs | Receipt text (Hindi / Tamil / Marathi) for print or WhatsApp, Tally Prime XML voucher (checked to balance), daily CSV. |
| Workspaces | Each mandi has its own registry, fee schedule, lots and optional PIN. |
| Offline | Entries made without a connection are queued on the device per workspace and replayed with "Sync Now". Parsing happens on sync (see limitations). |

## How it uses Wispr Flow

Mandi speech is the hard case for dictation: code-mixed Hindi/Tamil with English trade words,
spoken numbers, and proper names nobody's keyboard knows ("Ramesh Patidar", "Mahalaxmi Onion Exports").

1. **Wispr Flow API as the speech layer.** With `WISPR_API_KEY` set, the mic records 16 kHz mono
   WAV in the browser and the server sends it to Wispr's REST transcription endpoint
   (`backend/ai_voice.py`, `build_wispr_payload`). Each request carries **that mandi's registry as
   `context.dictionary_context`** — farmer, buyer and crop names in Latin, Devanagari and Tamil
   script — so Wispr spells today's parties the way the ledger stores them. Language is sent as
   `[hi, en]` / `[ta, en]` / `[mr, en]` because auction speech mixes English into every language.
2. **Deterministic checks after Wispr.** Wispr's transcript goes through the same number parser,
   registry matching and price-band safety gate as typed input. Wispr decides *what was said*;
   BoliLedger decides *whether it can be billed*. Nothing touches money without that check.
3. **Wispr Flow desktop dictation works too.** The command box is a plain text field, so operators
   who already use the Wispr Flow app can dictate into it directly; the server never sees the audio.

Check a key end to end with `python scripts/wispr_smoke_test.py recording.wav` (one request,
scratch database, other providers off).

If Wispr is unreachable, the recording goes to Gemini when that key is set; otherwise the API
answers `503` and nothing is written. Typed input keeps working either way.
Gemini (`GEMINI_API_KEY`) is an optional second extractor whose output is re-validated the same way;
no model ever computes an amount. Without any key, typed input and the browser's speech recognition
go through the local parser.

## Architecture

```
Browser (vanilla JS)  ──HTTPS──►  FastAPI (backend/main.py)
                                   ├─ nlp_engine.py   numbers, intents, registry matching, safety gate
                                   ├─ ai_voice.py     optional Gemini / Wispr / Sarvam, output re-validated
                                   ├─ settlement.py   Decimal settlement, receipt text, Tally XML
                                   └─ database.py     SQLite or PostgreSQL (Supabase)
```

Details: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) · API: [docs/API.md](docs/API.md)

**Stack:** Python 3.12, FastAPI, Pydantic, SQLite / PostgreSQL (psycopg 3), vanilla HTML/CSS/JS, pytest.

## Run locally

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
copy .env.example .env      # optional: add GEMINI_API_KEY, DATABASE_URL
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --reload --port 8000
```

Open <http://localhost:8000> and choose the **Indore APMC (Demo)** workspace.
With no `DATABASE_URL`, data is stored in `backend/boliledger.db`.

## Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

160 tests: hand-computed settlement figures, number parsing, safety gate, finalize/immutability,
workspace isolation, PIN throttling, production-config checks, mocked Gemini validation and the Wispr request schema. Tests use a
throwaway database and never call a cloud API. See [docs/TESTING.md](docs/TESTING.md).

## Docker

```powershell
# Starts out-of-the-box with no .env file or API keys required (local SQLite + local NLP)
docker compose up --build
```

Open <http://localhost:8000>. Data persists in the `boliledger_data` volume. For production deployments, set `APP_ENV=production` and a 32+ character `APP_SECRET` in `.env` (see `.env.example` and [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md)).

## Documentation

- [Hackathon demo script and fallback](docs/HACKATHON_DEMO.md)
- [Development](docs/DEVELOPMENT.md) · [Deployment](docs/DEPLOYMENT.md) · [Security](docs/SECURITY.md)
- [Known limitations](docs/KNOWN_LIMITATIONS.md)
- [Engineering audit](docs/ENGINEERING_AUDIT.md) · [Readiness report](docs/FINAL_READINESS_REPORT.md)
- [User guide with screenshots](HOW_IT_WORKS.md)

## Known limitations (short)

No user accounts (a workspace PIN is the only access control), no server-side speech recognition
without a cloud key, GST treatment of aadat needs confirmation by a tax professional, single-process
PIN throttling. Full list: [docs/KNOWN_LIMITATIONS.md](docs/KNOWN_LIMITATIONS.md).

## Contributing

Open an issue or pull request. Changes to `backend/settlement.py` need a test with expected values
worked out by hand, as in `tests/test_settlement.py`. CI runs lint, tests, a dependency audit and a
container smoke test on every push.
