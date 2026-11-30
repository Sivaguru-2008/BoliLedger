# Security

## Access model

BoliLedger has no user accounts. Each mandi **workspace** may have a numeric PIN (4–12 digits).

* The PIN is stored as `HMAC-SHA256(APP_SECRET, pin)`.
* Unlocking returns a token `HMAC-SHA256(APP_SECRET, mandi_id:pin_hash)`. It is bound to one
  workspace, has no expiry, and becomes invalid when the PIN changes.
* The browser keeps tokens in `localStorage` and sends them only in the `X-Mandi-Token` header.
  Tokens in URLs are ignored so they never reach access logs or browser history.
* Failed unlocks are throttled: 10 per client IP and workspace in 15 minutes, then `429`.
* In `APP_ENV=production` every new workspace (other than the demo) must have a PIN, the PIN cannot
  be removed, and the workspace list shows only the current and demo workspaces.
* A workspace **without** a PIN is readable and writable by anyone who knows its ID. That is the
  intended behaviour for the public demo workspace only.

Workspace isolation is enforced by `mandi_id` on every query and by the token check on every
workspace route. `tests/test_isolation_security.py` checks twelve routes against cross-workspace
tokens, body/query mismatches and missing tokens.

## Configuration safeguards

* Production refuses to start with a missing, short (< 32) or placeholder `APP_SECRET`, or with
  `CORS_ORIGINS=*` (`backend/config.py`).
* No CORS headers are sent unless `CORS_ORIGINS` lists origins.
* `docker-compose.yml` has no default secret; Render generates one.
* Rotating `APP_SECRET` invalidates all PIN hashes and tokens. Plan rotation as: announce, rotate,
  have each mandi set a new PIN.

## Input handling

* Request bodies are validated by Pydantic (lengths, non-negative money and weights, fee 0–100 %).
* All SQL is parameterised. Workspace IDs are reduced to `[a-z0-9_-]`, max 40 characters.
* Audio uploads: `audio/*` only, size limit (`MAX_AUDIO_BYTES`, default 10 MB), processed in the
  worker pool.
* Model output (Gemini) is untrusted input: names re-matched to the registry, numbers coerced,
  safety gate applied, malformed output discarded.
* CSV export prefixes cells starting with `= + - @` to stop spreadsheet formula injection.
* Tally XML escapes all names.

## Browser

* Content-Security-Policy on the app: scripts from the same origin (and `blob:` for the audio
  worklet), no inline scripts or handlers, `frame-ancestors 'none'`.
* Also sent: `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, `X-Frame-Options: DENY`,
  `Permissions-Policy` limiting the microphone to this origin.
* Server data is rendered with `escapeHtml`/`textContent`; actions use `data-*` attributes and a
  delegated listener (the former inline `onclick` with a buyer name was an XSS path).

## Secrets and logs

* `.env`, database files and caches are git- and docker-ignored.
* The Gemini key is sent in the `x-goog-api-key` header, not the URL. `httpx` request logging is
  turned down to WARNING.
* Error responses never include stack traces; unexpected errors are logged server-side.

## Known gaps

* No rate limiting other than the PIN throttle; a public deployment with AI keys can be used to
  spend Gemini quota through an open (PIN-less) workspace. Use PINs and provider-side quotas.
* The throttle is in memory and per process; behind a proxy without `FORWARDED_ALLOW_IPS` all
  clients share one IP, so ten bad attempts lock that workspace's unlock for 15 minutes.
* Tokens do not expire and cannot be revoked individually (only by changing the PIN).
* No CSRF token: tokens are sent in a custom header, which a cross-site form cannot set.

Dependency check (`pip-audit -r requirements.txt`, 2026-11-30): no known vulnerabilities.
