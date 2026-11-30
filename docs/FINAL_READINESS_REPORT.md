# Final readiness report

Branch `chore/production-readiness` from `main` @ `f8aaa78`. Date: 2026-11-30. Nothing has been
committed, pushed or deployed.

## 1. Executive summary

The original application worked on its happy path, but its central promise — no silent financial
error — did not hold. Seventeen defects were reproduced against the original code
([ENGINEERING_AUDIT.md](ENGINEERING_AUDIT.md)): a flagged ₹22,000 rate could be finalized; viewing a
receipt re-settled the lot with the current fees; a voice bid could overwrite a finalized lot; "haan
2200" could write 2200 into the buyer's name; "Khandelwal" was read as "haan"; "teis sau pachas"
(2350) was saved as 2300; a misheard lot number created an unchecked phantom lot; negative bags
raised the payout. Postgres shared one connection across threads and silently fell back to SQLite.

All reproduced defects are fixed, each with a regression test. The suite went from 9 to 160 tests,
all passing. The demo sequence is itself a test. Production configuration now fails closed.

Residual risk is concentrated in what could not be exercised here: real cloud AI calls, PostgreSQL,
microphone capture, and a real Render deployment (§14–15).

## 2. Original architecture assessment

Sound shape for a hackathon MVP: one FastAPI process, a deterministic settlement module, a local
parser with optional LLM, multi-tenant tables keyed by `mandi_id`, parameterised SQL. Kept as is.
The weakness was that lot state was written ad hoc by every endpoint, so invariants (flagged ⇒ not
billable, finalized ⇒ immutable, settlement follows values) were not enforced anywhere.

## 3. Changes made

* **State machine:** every lot write goes through `_write_lot`, which derives state and settlement
  from stored values; finalized lots are guarded in SQL and in code; flagged lots carry no
  settlement and cannot be finalized; a read-only receipt endpoint replaces re-finalizing.
* **Settlement:** Decimal arithmetic, ROUND_HALF_UP per line, input validation, Tally voucher dated
  at finalization and refused if unbalanced. Formulas unchanged.
* **Language layer:** general Hindi/Marathi number parser; whole-word intent keywords; whole-word
  alias matching; unknown crops and unknown lot numbers held; confirmations routed by field type and
  refused when ambiguous; a spoken farmer/crop that contradicts the gate entry blocks the write.
* **AI:** Gemini output canonicalised against the registry, coerced, band-checked; malformed output
  falls back to the local parser; key moved from URL to header.
* **Database:** per-thread Postgres connections, no silent fallback (503 instead), one transaction
  per voice utterance, no workspace creation on read.
* **Security/config:** production refuses weak `APP_SECRET` / wildcard CORS; header-only tokens;
  PIN throttling; authenticated TTS; upload type/size limits; PIN required for new production
  workspaces; tenant list hidden in production; CSP and security headers; CSV formula-injection guard.
* **Frontend:** inline handlers removed (XSS), error notices, busy/disabled states, confirm before
  finalize/delete, per-workspace offline queue that survives failed syncs, header-token downloads,
  paisa formatting, Escape/focus handling for dialogs, pinch-zoom re-enabled, phone layout for the
  voice dock (the mic button was off-screen at 375 px).
* **Delivery:** pinned dependencies, dev requirements split, non-root Docker image with health
  check and graceful shutdown, compose without a default secret, Render blueprint with generated
  secret and health check, GitHub Actions CI.
* **Demo:** Reset restores lots, registry and fees so the demo is repeatable.

## 4. Files

**Modified:** `backend/{main,database,nlp_engine,ai_voice,settlement}.py`, `frontend/{app.js,index.html,styles.css}`,
`tests/test_boliledger.py` (CSV token moved to header), `Dockerfile`, `docker-compose.yml`,
`render.yaml`, `requirements.txt`, `.env.example`, `.gitignore`, `.dockerignore`, `README.md`, `HOW_IT_WORKS.md`.

**Added:** `backend/config.py`, `requirements-dev.txt`, `.github/workflows/ci.yml`, `CLAUDE.md`,
`tests/{conftest,test_settlement,test_nlp,test_ledger_integrity,test_isolation_security,test_ai_validation,test_demo_script}.py`,
`docs/{ENGINEERING_AUDIT,ARCHITECTURE,API,DEVELOPMENT,DEPLOYMENT,SECURITY,TESTING,KNOWN_LIMITATIONS,HACKATHON_DEMO,FINAL_READINESS_REPORT}.md`.

**Removed:** none. (Not added: `LICENSE` — choosing a licence is the owner's decision.)

## 5. Critical bugs discovered

See the P0 table in [ENGINEERING_AUDIT.md](ENGINEERING_AUDIT.md). Every P0/P1 item maps to a test
in `test_ledger_integrity.py`, `test_isolation_security.py`, `test_ai_validation.py`,
`test_nlp.py` or `test_settlement.py`.

## 6. Security improvements

Summarised in [SECURITY.md](SECURITY.md). Verified by tests: cross-workspace access refused on 12
routes; PIN brute force throttled; query-string tokens ignored; unsafe production config refused;
CSP/headers present; uploads limited. Verified by running the container: refusal without secret and
with `CORS_ORIGINS=*`; non-root user. `pip-audit -r requirements.txt`: no known vulnerabilities.

## 7. Financial correctness verification

`tests/test_settlement.py` checks 8 settlements against values computed by hand in the comments
(standard lot, GST off, custom fees, exact half-paisa, fractional weight and rate, ₹100-crore scale,
zero rate/weight, cut = weight), 10 invalid-input cases, Tally balance for 4 settlements, voucher
date and escaping, and receipt figures in three languages. `test_same_figures_in_record_receipt_csv_and_tally`
checks that the stored record, receipt, CSV, Tally voucher and daily summary carry the same amounts.
In the browser, lot 14 (21.33 qtl × ₹2,350) produced gross ₹50,125.50, payable ₹49,621.50 and a
voucher summing to 0 paise, matching hand calculation.

Behaviour change to note: rounding is now ROUND_HALF_UP on exact decimal values. Lots whose line
items fall exactly on half a paisa differ by ₹0.01 from the old float result (e.g. 2 % of ₹1,000.25
is now ₹20.01, was ₹20.00). Fee formulas and who pays what are unchanged.

## 8. AI and voice reliability

Local path: deterministic and tested in five language styles. Gemini path: tested with a mocked
provider for hostile and malformed outputs (§ `test_ai_validation.py`); the model cannot bypass the
gate, invent a lot, or put an unregistered buyer on a bill unflagged. **Not verified:** real Gemini,
Wispr and Sarvam calls (the configured model names were not called — doing so needs your approval
because it uses your API key), microphone capture/WAV upload, browser speech recognition.

## 9. Frontend

Manual pass in the desktop app's browser: full typed demo flow at desktop and 375 px, Tamil and
Devanagari rendering, Escape to close dialogs, no console errors under CSP, no horizontal overflow.
Not covered: keyboard-only walkthrough of every dialog, screen reader, real phones.

## 10. Automated test results

```
python -m pytest -p no:cacheprovider -q
160 passed, 1 warning (StarletteDeprecationWarning, test client only)
```

Also run from a clean copy of only the files that would be committed (no `.env`, no local
database): 160 passed, server starts and serves the UI.

Run in a fresh venv built from `requirements-dev.txt` on Windows 11, Python 3.12.10.
`ruff check backend tests --select E9,F`: clean. `node --check frontend/app.js`: clean.

## 11. CI results

`.github/workflows/ci.yml` (test, dependency-audit, docker jobs) was written and its steps were run
locally with the same commands, but it **has not run on GitHub** because nothing was pushed.

## 12. Deployment readiness

Docker: built and run locally (Docker 29.10.1) — refuses unsafe config, health OK, non-root, data
persisted across stop/start, SIGTERM shutdown in ~1 s. Compose: refuses to start without
`APP_SECRET`. Render: blueprint parses; not deployed.

Your local `.env` has `CORS_ORIGINS=*` and no `APP_SECRET`. Local `uvicorn` (development mode)
still runs; `docker compose up` will stop with a clear message until you add `APP_SECRET` and
remove the `*`.

## 13. Hackathon demonstration readiness

[HACKATHON_DEMO.md](HACKATHON_DEMO.md): 12-step script with exact commands and expected figures,
dependency checklist and recovery steps. The script runs as `tests/test_demo_script.py` with AI
disabled, so the typed path is a verified fallback. Present typed input as typed, not as speech.

## 14. Remaining limitations

[KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md). Most important: GST on aadat needs tax review; PIN-only
access with non-expiring tokens; offline mode is a queue, not offline parsing; no speech recognition
without a cloud service.

## 15. Unresolved risks

1. **PostgreSQL path untested.** Connection handling was rewritten (per-thread connections); it is
   exercised only by code review. Run the app against a staging Supabase database before relying on it.
2. **Live AI path untested.** Model names, latency and real extraction quality are unknown in this
   environment. A Gemini hang costs up to 2 × 20 s before fallback.
3. **Render deploy untested.**
4. **Existing databases:** lots stored by the old code may hold stale settlements (P0-4) or a
   finalized settlement that was re-computed when a receipt was viewed (P0-3). The new code does not
   rewrite historic rows. Review finalized lots created before this change if they matter.
5. Mic-heavy demo in a noisy hall.

## 16. Reproducing the verification

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -p no:cacheprovider -q
.\.venv\Scripts\ruff.exe check backend tests --select E9,F
node --check frontend/app.js
.\.venv\Scripts\pip-audit.exe -r requirements.txt        # after: pip install pip-audit
docker build -t boliledger:check .
docker run --rm boliledger:check                         # must refuse: APP_SECRET is not set
```

## 17. Hackathon submission check (Wispr Flow), 2026-11-30

No public rules were found for a "Wispr Flow × Scaler" event, so the check covered what any
Wispr-sponsored judge will look at plus general submission hygiene.

Found and fixed:

1. **Wispr API request did not match Wispr's documented schema.** The mandi vocabulary was sent as
   `context.before_text`; Wispr expects text fields under `context.textbox_contents` and custom
   vocabulary in `context.dictionary_context`. The request now sends the registry (Latin,
   Devanagari, Tamil names) as `dictionary_context`, `context.app`, a short `content_text`, and
   `[lang, "en"]` languages. Failures are logged instead of silently returning nothing.
   Tests: `test_wispr_request_matches_documented_schema`, `test_wispr_failure_is_reported_not_guessed`.
2. **Audio encoder:** 8 kHz microphones produced files labelled 16 kHz with half the samples
   (played at double speed) and high-frequency noise aliased into speech at full level. Now
   resampled correctly (measured: 15 kHz noise 0.500 → 0.039; 440 Hz speech unchanged).
3. **Header label** claimed "Wispr + Gemini AI" whenever a Wispr key existed; it now lists the
   engines actually configured.
4. **All six screenshots showed an older UI** (different theme, a demo strip that no longer exists).
   Retaken from the current app; guide captions updated.
5. **Phone layout:** sticky header used 20 % of a 375 px screen (now scrolls away); amounts like
   "-₹504.00" broke across lines (fixed).
6. README now explains how Wispr Flow is used; the demo guide has a Wispr segment, a live-check
   step and a submission checklist.

7. **Live Wispr test (attempted 2026-11-30): not run.** `WISPR_API_KEY` is empty in the local
   `.env`, so no request was sent; with the current configuration the mic uses Gemini only.
   `scripts/wispr_smoke_test.py` was added to run the check in one command once a key is set; its
   happy path was exercised against a mocked Wispr response (provider `wispr+local`, lot 14 locked
   at ₹2,240.00), and it exits without sending anything when the key is missing.

Still required from the team before submitting: obtain a Wispr API key and run the smoke test,
push the branch, record the demo video, deploy if a hosted link is required, choose a licence if the
rules require one, and confirm the event rules.

## Status

| Category | Status | Evidence |
|---|---|---|
| Backend | PASS | 160 tests; API error paths covered in `test_ledger_integrity.py` |
| Database | PASS (SQLite) / UNVERIFIED (PostgreSQL) | Isolation and transaction tests run on SQLite; Postgres by review only |
| Financial logic | PASS | Hand-computed cases in `test_settlement.py`; cross-output consistency test; browser check |
| AI/voice | PASS (local parser, mocked Gemini, Wispr request schema) / UNVERIFIED (live Wispr/Gemini calls, microphone) | `test_nlp.py`, `test_ai_validation.py` |
| Frontend | PASS (manual, typed flow) | Browser pass at desktop and 375 px, no console errors; screenshots retaken from the current UI |
| Security | PASS with documented gaps | `test_isolation_security.py`, container refusal checks, pip-audit clean; see SECURITY.md gaps |
| CI/CD | UNVERIFIED | Workflow written; steps run locally; never run on GitHub |
| Deployment | PASS (Docker) / UNVERIFIED (Render) | Container checks above |
| Documentation | PASS | Reviewed against code; outdated claims in HOW_IT_WORKS.md corrected |
| Demo readiness | PASS (typed path) / UNVERIFIED (live voice) | `test_demo_script.py`; HACKATHON_DEMO.md |
