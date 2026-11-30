# Architecture

One FastAPI process serves both the API (`/api/*`) and the static frontend (`/`, `/static/*`).
There are no other services.

```mermaid
flowchart LR
    UI["Browser UI<br/>frontend/app.js"] -->|"/api/* + X-Mandi-Token"| API["FastAPI<br/>backend/main.py"]
    API --> NLP["nlp_engine.py<br/>numbers · intent · registry match · safety gate"]
    API --> AI["ai_voice.py<br/>Gemini / Wispr / Sarvam (optional)"]
    AI -->|"extraction re-validated by"| NLP
    API --> SET["settlement.py<br/>Decimal settlement · receipt · Tally XML"]
    API --> DB["database.py"]
    DB --> SQLITE[("SQLite file")]
    DB --> PG[("PostgreSQL / Supabase")]
    AI -.->|HTTPS| CLOUD["generativelanguage.googleapis.com<br/>platform-api.wisprflow.ai<br/>api.sarvam.ai"]
```

## Modules

| File | Responsibility |
|---|---|
| `backend/main.py` | Routes, request validation, workspace auth, **lot state machine** (`_derive_state`, `_write_lot`), voice persistence, PIN throttle, security headers. |
| `backend/nlp_engine.py` | Spoken-number normalisation (Hindi/Marathi general parser, Tamil/Tanglish parser), intent detection, registry matching, `rate_anomaly` and `apply_safety_gates`, `parse_utterance`. |
| `backend/ai_voice.py` | Calls Wispr Flow (speech-to-text, with the mandi registry sent as `dictionary_context`), Gemini (text or audio extraction) and Sarvam (TTS). Converts model JSON into the same result shape as the local parser and re-validates it. |
| `backend/settlement.py` | `compute_settlement` (Decimal, ROUND_HALF_UP per line), `generate_tally_xml` (refuses an unbalanced voucher), `build_whatsapp_patti_text`. |
| `backend/database.py` | Schema creation and light migration, SQLite/Postgres adapter, PIN hashing and tokens, CRUD helpers. |
| `backend/config.py` | `APP_ENV`, secret handling and the production start-up check. |

## Lot lifecycle

State is never written directly by an endpoint. Every write goes through `_write_lot`, which
derives state and settlement from the stored values:

```mermaid
stateDiagram-v2
    [*] --> GATE_ENTRY: lot created (form or voice with farmer + crop)
    GATE_ENTRY --> AUCTION_LOCKED: buyer + rate, no review flags
    GATE_ENTRY --> REVIEW_FLAGGED: any review flag
    AUCTION_LOCKED --> TULAI_RECONCILED: weight recorded
    AUCTION_LOCKED --> REVIEW_FLAGGED: any review flag
    REVIEW_FLAGGED --> AUCTION_LOCKED: flags resolved, no weight
    REVIEW_FLAGGED --> TULAI_RECONCILED: flags resolved, weight present
    TULAI_RECONCILED --> REVIEW_FLAGGED: corrected value flagged
    TULAI_RECONCILED --> FINALIZED: finalize
    FINALIZED --> [*]
```

Rules enforced in code:

* `REVIEW_FLAGGED` lots have **no settlement** and cannot be finalized.
* `FINALIZED` lots reject every write (SQL guard `state != 'FINALIZED'` plus explicit checks);
  the receipt endpoint (`GET /api/lots/{id}/patti`) reads the stored settlement and never recomputes.
* Tally XML is produced only for finalized lots; its date is the finalization date.

## Voice pipeline

```mermaid
sequenceDiagram
    participant U as Operator
    participant B as Browser
    participant A as API
    participant G as Gemini (optional)
    participant N as nlp_engine
    participant D as Database
    U->>B: speaks / types
    alt Gemini key set and recording
        B->>A: POST /api/voice/audio (WAV)
        A->>G: audio + registry context
        G-->>A: JSON (transcript, stage, fields)
        A->>N: canonicalise names, coerce numbers, safety gate
    else text or browser speech recognition
        B->>A: POST /api/voice/process (text)
        A->>G: text (if key set)
        G-->>A: JSON, or failure
        A->>N: re-validate, or parse locally on failure
    end
    A->>D: one transaction: voice_event + lot update
    A-->>B: lot, spoken confirmation text
```

What the model is allowed to decide: the transcript and which fields were said.
What it is not: names are re-matched against the registry; numbers are coerced and band-checked;
confidence for buyers comes from registry matching, not from the model; unknown lot numbers are
refused; malformed output falls back to the local parser.

## Data model

| Table | Key columns |
|---|---|
| `mandi_settings` | `mandi_id` (PK), fee percentages, per-bag charges, `apply_gst_on_aadat`, `pin_hash` |
| `mandi_registry` | `mandi_id`, `entity_type` (FARMER/BUYER/CROP), names, aliases (JSON), `modal_min/max` |
| `lots` | `UNIQUE(mandi_id, lot_id)`, farmer, crop, buyer, rate, bags, weight, cut, `state`, `anomaly_flags_json`, `settlement_json` |
| `voice_events` | `mandi_id`, `lot_id`, stage, raw and normalised transcript, extracted slots, provider |

Every query filters on `mandi_id`. There are no foreign keys; names on lots are stored as text
so later registry edits do not rewrite history.

## Database connections

* SQLite: a new connection per operation (`timeout=10`).
* PostgreSQL: one connection per worker thread (thread-local), so two requests never share a
  transaction. If Postgres is unreachable the API returns 503; it does not fall back to SQLite.
