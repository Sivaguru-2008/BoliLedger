# API

All endpoints are JSON unless noted. FastAPI also serves an OpenAPI view at `/docs`.

**Workspace selection:** `?mandi_id=<id>` (or `X-Mandi-Id` header, or `mandi_id` in a JSON body
where the model has it). Default: `default` (the demo workspace).

**Authentication:** a workspace with a PIN requires `X-Mandi-Token: <token>` (from create or
unlock). Tokens in query strings are ignored. Missing/invalid token → `401`.

**Errors:** `{"detail": "..."}` with `400` (bad value), `401`, `403`, `404`, `409` (state conflict,
e.g. finalized lot), `413`/`415` (upload), `422` (schema validation), `429` (PIN throttle),
`503` (database or cloud speech unavailable).

## Workspaces

| Method | Path | Notes |
|---|---|---|
| GET | `/api/health` | `{status, db_ok, db_backend, gemini_enabled, ...}`; `503` if the database is down |
| GET | `/api/workspace` | Settings, registry, lots. `404` for unknown workspace (never auto-created). Locked workspaces return `locked: true` and no data. |
| POST | `/api/workspace` | `{mandi_id, display_name?, pin?, load_sample}`. Creates if new (PIN 4–12 digits; required in production), otherwise loads. Never seeds an existing workspace. |
| POST | `/api/workspace/unlock` | `{mandi_id, pin}` → `{token}`. 10 failures per IP+workspace in 15 min → `429`. |
| PUT | `/api/workspace/settings` | Fees (0–100 %), per-bag charges (≥ 0), GST toggle, `pin` / `clear_pin`. Returns a new token when the PIN changes. |
| POST | `/api/reset-demo` | Demo workspace only (`403` otherwise). Restores sample lots, registry and default fees. |

## Registry

| Method | Path | Notes |
|---|---|---|
| GET | `/api/registry` | `{FARMER: [...], BUYER: [...], CROP: [...]}` |
| POST | `/api/registry` | `{entity_type, canonical_name, hindi_name?, tamil_name?, aliases?, phone?, modal_min?, modal_max?}`; duplicate name → `409`; `modal_min > modal_max` → `400` |
| DELETE | `/api/registry/{id}` | |

## Lots

| Method | Path | Notes |
|---|---|---|
| GET | `/api/lots` | |
| POST | `/api/lots` | `{lot_id?, farmer_name, crop_name, bags}`; duplicate → `409` |
| PATCH | `/api/lots/{id}` | Any of farmer, crop, buyer, rate, bags, weight, cut (all ≥ 0). A changed rate is band-checked again. Finalized → `409`. |
| POST | `/api/lots/{id}/split` | `{split_bags, new_lot_id?}`; only before weighment |
| DELETE | `/api/lots/{id}` | Finalized → `409` |
| POST | `/api/lots/resolve-anomaly` | `{lot_id, field: rate_per_qtl|buyer_name|net_weight_qtl, value}` — explicit human confirmation |
| POST | `/api/lots/{id}/finalize?lang=` | Requires buyer, rate, weight and no review flags. Already finalized → `409`. Returns `whatsapp_text`. |
| GET | `/api/lots/{id}/patti?lang=` | Stored receipt of a finalized lot (read-only) |
| GET | `/api/lots/{id}/tally-xml` | `application/xml` attachment; finalized lots only |

## Voice

| Method | Path | Notes |
|---|---|---|
| POST | `/api/voice/process` | `{transcript (1–1000 chars), lang, mandi_id?}` |
| POST | `/api/voice/audio` | multipart `file` (audio/*, ≤ `MAX_AUDIO_BYTES`, default 10 MB), `lang`, `mandi_id`. `503` when no cloud speech provider is configured or reachable. |
| POST | `/api/tts` | `{text ≤ 300, lang}` → `{audio_base64}` (Sarvam) or null. Requires workspace auth. |

Voice response: `{parsed: {stage, slots, confidences, anomalies, provider, ...}, lot, tts_text, tts_lang}`.
`stage` is `BOLI`, `TULAI`, `CONFIRM`, `QUERY` or `UNCLEAR`. `QUERY` and `UNCLEAR` never write to a lot.

## Reports

| Method | Path | Notes |
|---|---|---|
| GET | `/api/audit?limit=` | Totals (summed in paise) and the latest voice events (limit 1–200) |
| GET | `/api/report/csv` | Daily CSV; text cells starting with `= + - @` are prefixed with `'` |
