# BoliLedger Engineering Audit

Audit of commit `f8aaa78` (main), written before any change was made.
Every defect listed under "Confirmed defects" was reproduced by running the
original code against a scratch SQLite database; the expected/actual values are the
ones that the reproduction printed.

## 1. Architecture as found

```
Browser (frontend/index.html, app.js, styles.css — vanilla JS, no build step)
   │  fetch /api/*   (X-Mandi-Token header, or ?token= query for downloads)
   ▼
FastAPI app (backend/main.py)
   ├── nlp_engine.py   deterministic number normalisation, fuzzy registry match,
   │                   intent detection, modal-band safety gate
   ├── ai_voice.py     optional Gemini (text + audio), Wispr STT, Sarvam TTS;
   │                   falls back to nlp_engine for text, raises for audio
   ├── settlement.py   fee/GST arithmetic, Tally XML, WhatsApp receipt text
   └── database.py     SQLite (default) or Postgres via psycopg; one adapter that
                       rewrites `?` placeholders to `%s`
```

Tables: `mandi_settings`, `mandi_registry`, `lots`, `voice_events`. Every table
carries `mandi_id`; every query in `database.py` and `main.py` filters on it.
Lot state is a string column moved through
`GATE_ENTRY → AUCTION_LOCKED / REVIEW_FLAGGED → TULAI_RECONCILED → FINALIZED`,
but there is no single place that enforces the transitions: each endpoint writes
`state` directly.

### Request flow traced

| Step | Code |
|---|---|
| Frontend boot, workspace load | `app.js` `fetchWorkspace()` → `GET /api/workspace` |
| Workspace create / switch | `POST /api/workspace`, `switchWorkspace()` (localStorage + `?mandi=`) |
| PIN unlock | `POST /api/workspace/unlock` → HMAC token stored per mandi in localStorage |
| Registry | `GET/POST/DELETE /api/registry` → `database.add_registry_item` etc. |
| Lot create | `POST /api/lots` → `database.create_lot` |
| Voice (text) | `POST /api/voice/process` → `ai_voice.parse_text_smart` → Gemini or `nlp_engine.parse_utterance` → `main._persist_voice_result` |
| Voice (audio) | `POST /api/voice/audio` → `ai_voice.parse_audio_smart` (Wispr → Gemini text, else Gemini audio; no local path) |
| Safety gate | `nlp_engine.apply_safety_gates` (buyer confidence, missing rate, ±20 % modal band) |
| Anomaly resolution | `POST /api/lots/resolve-anomaly` and voice `CONFIRM` → `main._apply_anomaly_override` |
| Tulai | voice `TULAI` branch in `_persist_voice_result`, or `PATCH /api/lots/{id}` |
| Settlement | `settlement.compute_settlement` via `main._compute_with_settings` |
| Finalize | `POST /api/lots/{id}/finalize` |
| Receipt | `settlement.build_whatsapp_patti_text`, returned by finalize |
| Tally export | `GET /api/lots/{id}/tally-xml` → `settlement.generate_tally_xml` |
| Offline | `app.js` text queue in localStorage, WAV blobs in IndexedDB, replayed by "Sync Now" |

## 2. Confirmed defects

### P0 — financial correctness / data integrity

| # | Defect | Evidence (original code) | Location |
|---|---|---|---|
| P0-1 | **Finalize bypasses the safety gate.** A lot flagged for a ₹22,000 onion rate can be finalized; finalize also wipes `anomaly_flags_json`. | Lot 15 flagged at ₹22,000 → `POST /finalize` returned 200, rate 22000 finalized. | `main.py` `finalize_lot` |
| P0-2 | **Finalized lots are mutable.** A later voice Boli overwrites a FINALIZED lot (rate, buyer, state → `AUCTION_LOCKED`). `resolve-anomaly`, `split` and `DELETE` also do not check state. | Finalized lot 15 → voice "… 2300 rupaye …" → state `AUCTION_LOCKED`, rate 2300. `DELETE /api/lots/14` on a finalized lot → 200, lot gone. | `_persist_voice_result`, `_apply_anomaly_override`, `remove_lot` |
| P0-3 | **"View & Share Receipt" re-finalizes the lot**, recomputing the stored settlement with the *current* fee settings. Changing a fee after finalization silently changes a settled bill. | Buyer receivable 49,738.15 → 51,410.42 after APMC fee changed and receipt reopened. | `app.js` `openPatti` → `POST /finalize`; finalize has no already-finalized check |
| P0-4 | **Settlement goes stale after a rate correction.** A Boli after Tulai updates `rate_per_qtl` but keeps the old settlement and regresses state to `AUCTION_LOCKED`. | Rate corrected to 2400; stored gross still 47,779.20 (= 21.33 × 2240). | `_persist_voice_result` BOLI branch |
| P0-5 | **Safety gate is skipped whenever the crop is not an exact registry name.** A misheard lot number creates a phantom "Unknown Farmer / Unspecified" lot and a ₹22,000 rate is accepted unflagged. The same happens when Gemini returns "Wheat" instead of "Wheat (Gehu)". | "Lot 41 22000 rupaye Gupta Traders" → new lot 41, `AUCTION_LOCKED`. | `apply_safety_gates` (`crop_obj is None` → no band check), `_persist_voice_result` insert |
| P0-6 | **Voice confirmation writes into the wrong field.** When a lot has both a buyer and a rate anomaly, "haan 2200" sets `buyer_name = "2200.0"`. | Reproduced exactly. | `_persist_voice_result` uses `anomaly_flags[0]` |
| P0-7 | **Voice confirmation picks an arbitrary lot.** With two flagged lots, a bare "haan" applies the *suggested* value to the first one. | Lot 14 (₹22,400) silently set to ₹2,240. | `parse_utterance` CONFIRM (`flagged[0]`) |
| P0-8 | **Intent detection uses substring matching**, so "han" inside *Khandelwal*, *Chauhan*, *chana* turns a Boli into a CONFIRM. | "Lot 15 Khandelwal 2200" → `CONFIRM`; the bid is not recorded. | `detect_intent` |
| P0-9 | **Hindi number parsing is a fixed lookup table.** Any number not in the table is partially converted and the remainder dropped. | "teis sau pachas" (2350) → "2300 pachas" → rate 2300, in band, `AUCTION_LOCKED`. | `HINDI_NUMBER_PHRASES` |
| P0-10 | **No input validation on money fields.** Negative bags raise the farmer payout; negative rate is accepted by `PATCH`. | bags = −50 → net payable 20,600 on a 20,000 gross. | Pydantic models, `compute_settlement` |
| P0-11 | **Postgres: one connection is shared by all request threads.** `_get_pg_conn` rolls back any open transaction before reuse, which can discard another thread's uncommitted writes; one thread's commit commits another's partial work. | Code inspection (not reproduced — no Postgres in the audit environment). | `database._get_pg_conn` |
| P0-12 | **Silent Postgres → SQLite fallback.** If Postgres is unreachable, writes go to a local SQLite file (ephemeral on Render), splitting the ledger across two databases. | Code inspection. | `database.get_conn` |

### P1 — major reliability / security

| # | Defect | Location |
|---|---|---|
| P1-1 | Float arithmetic with Python `round()` (binary floats, banker's rounding). 2 % of ₹1,000.25 = 20.005 is stored as ₹20.00, not ₹20.01. | `settlement.compute_settlement` |
| P1-2 | Tally voucher can be exported for an unfinalized lot (zeros or draft values). Voucher date is the export date, not the settlement date. | `download_tally_xml`, `generate_tally_xml` |
| P1-3 | `APP_SECRET` falls back to a hard-coded string in code and in `docker-compose.yml`; production starts with it silently. Rotating the secret invalidates every stored PIN hash. | `database._app_secret`, `docker-compose.yml` |
| P1-4 | CORS defaults to `*` in code, compose and `render.yaml`. The UI is same-origin and needs no CORS at all. | `main.py`, configs |
| P1-5 | Workspace tokens are accepted in the query string and the UI puts them in download URLs, so they land in access logs and browser history. | `_extract_token`, `apiUrl(..., true)` |
| P1-6 | No brute-force protection on `/api/workspace/unlock` (4-digit PIN = 10,000 tries). | `unlock_workspace` |
| P1-7 | `/api/tts` has no authentication and proxies to the paid Sarvam API with the server's key. | `tts_audio` |
| P1-8 | `GET /api/workspace?mandi_id=x` (and every authenticated call) creates workspace `x` as a side effect; `GET /api/workspace` lists every workspace name to anonymous callers. | `fetch_settings` → `ensure_workspace`, `list_workspaces` |
| P1-9 | Stored XSS: `suggested_value` is placed inside an inline `onclick='…'` attribute. `escapeHtml` turns `'` into `&#39;`, which the browser decodes back before running the handler. Buyer names come from the registry or from Gemini output. | `app.js` `renderLots` |
| P1-10 | Offline queue: text items do not record the workspace, audio items record it but the upload ignores it, so queued entries are applied to whichever workspace is open at sync time. The queue is cleared *before* sending, so a failed sync loses entries. | `app.js` `sendTranscript`, `syncNowBtn` |
| P1-11 | `/api/voice/audio` is `async` but calls blocking `httpx.post` (up to 2 × 20 s), stalling the whole event loop; uploads have no size limit. | `process_audio` |
| P1-12 | Gemini output is trusted: self-reported confidences gate the buyer check, unregistered buyer names are accepted, non-numeric fields raise 500. | `ai_voice._gemini_payload_to_result` |
| P1-13 | Gemini API key sent as a URL query parameter (visible to any HTTP logging). | `ai_voice._call_gemini` |
| P1-14 | `reset-demo` deletes all lots (including finalized ones) in *any* workspace, and the default workspace has no PIN. | `reset_demo` |
| P1-15 | Tests run `reset-demo` against `backend/boliledger.db`, i.e. the developer's real local database, and depend on execution order. | `tests/test_boliledger.py` |
| P1-16 | Voice writes are not transactional: event insert, lot insert and lot update are three commits. | `_persist_voice_result` |

### P2 — usability / maintainability

* Frontend ignores most HTTP errors (`res.json()` of an error body, then renders `undefined`); no button is disabled during requests, so double submits are possible.
* `user-scalable=no, maximum-scale=1` disables pinch-zoom (accessibility).
* Modals have no Escape handling or focus management.
* Money is shown with `toLocaleString` without fixed decimals (₹47,812.5).
* Split is allowed after weighment (bags move, weight does not), leaving the source lot inconsistent.
* Registry accepts duplicate names, empty names and `modal_min > modal_max`.
* A lot weighed before it is auctioned is shown as "Ready to Settle" but finalize refuses it.
* `requirements.txt` is unpinned and includes `pytest`; the Docker image runs as root.
* README contains a machine-specific path (`C:\Users\hehe\...`); `HOW_IT_WORKS.md` describes UI that no longer exists ("Quick Demo Scenarios") and calls finalized lots immutable.

### P3 — minor

* Tamil receipt labels hamali+tulai as "கூலி + எடை கழிவு" (labour + weight cut) although the weight cut is already in the billable weight.
* Two unused imports / dead `detect_stage` helper; inconsistent `tts_hindi` / `tts_text` duplicate fields (kept for compatibility).

## 3. Items verified as correct (left alone)

* Fee arithmetic structure: billable weight = net − cut/100; APMC, RDF and aadat on gross; GST on aadat only; hamali + tulai per bag deducted from the farmer. The Tally voucher balances (debits = credits) for the reproduced lot.
* Every SQL statement is parameterised; `mandi_id` filtering is present on every query.
* PIN comparison uses `hmac.compare_digest`; tokens are bound to `mandi_id` and the PIN hash.
* Text in the UI is escaped (`escapeHtml` / `textContent`) everywhere except the inline handler noted in P1-9.

## 4. Domain items that need a human decision (not changed)

* **GST on aadat.** The code applies 5 % GST on commission (SAC 9986) when enabled. Commission-agent services for agricultural produce may be exempt under Notification 12/2017-CT(R); this needs confirmation by a tax professional. The rate is hard-coded at 5 %; only on/off is configurable.
* **Who bears which charge.** APMC fee, RDF and aadat are charged to the buyer; hamali and tulai to the farmer. This varies by state; it is configurable by percentage but not by party.

## 5. Remediation plan (priority order)

1. Centralise lot state + settlement recomputation in one function; enforce immutability of FINALIZED lots everywhere; finalize only from a clean `TULAI_RECONCILED` lot; add a read-only receipt endpoint. (P0-1…4)
2. Decimal arithmetic with ROUND_HALF_UP and input validation in `compute_settlement` and the API models. (P0-10, P1-1)
3. Safety gate: flag unknown crops; route confirmations by field type and refuse ambiguous lot targets; token-based intent keywords; general Hindi/Marathi number parser; validate and canonicalise Gemini output. (P0-5…9, P1-12)
4. Database: per-thread Postgres connections, no silent fallback, single transaction per voice write, no workspace creation on read. (P0-11, P0-12, P1-8, P1-16)
5. Security configuration: required `APP_SECRET` in production, no default CORS, header-only tokens, unlock throttling, authenticated TTS, upload limits, reset restricted to the demo workspace. (P1-3…7, P1-11, P1-13, P1-14)
6. Frontend: remove inline handlers, error handling and busy states, per-workspace offline queue that survives failure. (P1-9, P1-10, P2)
7. Isolated test fixtures, regression tests for every item above, CI.

## 6. Remediation status

Every defect in section 2 and the P2 items were addressed on branch `chore/production-readiness`
and each has a regression test; the two domain items in section 4 were deliberately left unchanged.
Details, test results and what remains unverified: [FINAL_READINESS_REPORT.md](FINAL_READINESS_REPORT.md).
