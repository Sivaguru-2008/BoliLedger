# Deployment

## Environment variables

| Variable | Required | Default | Purpose |
|---|---|---|---|
| `APP_ENV` | no | `development` | `production` enables the start-up safety check and PIN-required workspaces. The Docker image sets `production`. |
| `APP_SECRET` | **yes in production** | dev fallback | Signs PIN hashes and workspace tokens. ≥ 32 characters, not a placeholder. Changing it invalidates every PIN. |
| `DATABASE_URL` | recommended | — | `postgresql://...` (Supabase, Neon). Unset → SQLite. Unreachable → `503`, never a silent fallback. |
| `SQLITE_PATH` | no | `backend/boliledger.db` (`/app/data/boliledger.db` in Docker) | SQLite file location; must be on persistent storage. |
| `CORS_ORIGINS` | no | empty | Extra origins allowed to call the API. `*` is rejected in production. The bundled UI needs none. |
| `GEMINI_API_KEY` | no | — | Enables audio upload and Gemini extraction. |
| `GEMINI_MODEL`, `GEMINI_FALLBACK_MODEL` | no | `gemini-3.5-flash`, `gemini-3.1-flash-lite` | Model names. |
| `WISPR_API_KEY` | no | — | Wispr speech-to-text before extraction. |
| `SARVAM_API_KEY` | no | — | Regional TTS for spoken confirmations. |
| `BOLILEDGER_DISABLE_AI` | no | — | `1` disables every cloud call (demo fallback). |
| `BOLILEDGER_USE_SQLITE` | no | — | `1` ignores `DATABASE_URL`. |
| `MAX_AUDIO_BYTES` | no | 10485760 | Upload limit. |
| `LOG_LEVEL` | no | `INFO` | |
| `FORWARDED_ALLOW_IPS` | no | `127.0.0.1` | Read by uvicorn. Set to your reverse proxy's address so client IPs (used by PIN throttling) come from `X-Forwarded-For`. |

## Docker Compose (single host)

```powershell
python -c "import secrets; print('APP_SECRET=' + secrets.token_urlsafe(48))" >> .env
docker compose up --build -d
docker compose logs -f
```

* Compose refuses to start if `APP_SECRET` is missing.
* The container refuses to start with a weak secret or `CORS_ORIGINS=*`, runs as an unprivileged
  user, exposes `/api/health` to Docker's healthcheck and shuts down on `SIGTERM`.
* SQLite data lives in the `boliledger_data` volume. Back it up with
  `docker run --rm -v boliledger_data:/d -v ${PWD}:/b alpine cp /d/boliledger.db /b/`.
* Put a TLS-terminating reverse proxy (Caddy, nginx) in front for anything beyond a LAN.

Verified on 2026-11-30 (Docker 29.10.1): refusal without secret and with `CORS_ORIGINS=*`,
health check, non-root user, data persisting across `docker stop`/`start`, graceful shutdown.

## Render

`render.yaml` defines a Python web service with `APP_ENV=production`, a generated `APP_SECRET` and
`/api/health` as the health check.

1. Create the Blueprint from the repository.
2. Set `DATABASE_URL` to a Postgres database. **Without it, data is lost on every deploy or
   restart** — Render's local disk is ephemeral.
3. Optionally set the AI keys.

The Render deployment itself has not been exercised from this repository (no account was used);
treat `render.yaml` as unverified until the first deploy succeeds.

## Supabase / Postgres notes

* Tables are created on start-up (`CREATE TABLE IF NOT EXISTS`).
* The app opens one connection per worker thread (up to ~40 under load with uvicorn's default
  thread pool). On Supabase's free tier prefer the pooled connection string if you expect
  concurrency.
* `sslmode=require` is added automatically for non-local hosts.

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| `Refusing to start with an unsafe production configuration` | Set `APP_SECRET` (32+ chars) and remove `CORS_ORIGINS=*`, or run with `APP_ENV=development` locally. |
| `required variable APP_SECRET is missing` from compose | Add `APP_SECRET` to `.env`. |
| All requests `503 Database is unavailable` | `DATABASE_URL` host unreachable or credentials wrong; `/api/health` shows `db_ok: false`. |
| Existing workspace PINs stopped working | `APP_SECRET` changed. Restore the old value, or clear `pin_hash` for that workspace in the database and set a new PIN. |
| Microphone button reports "Cloud audio API key not set" | No `GEMINI_API_KEY`/`WISPR_API_KEY`. Type commands or use Chrome/Edge speech recognition (needs internet). |
| Voice replies are slow | Gemini is timing out (20 s per model). Set `BOLILEDGER_DISABLE_AI=1` and restart to use the local parser only. |
