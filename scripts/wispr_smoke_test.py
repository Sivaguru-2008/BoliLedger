"""Live check of the Wispr Flow integration: sends ONE recording through BoliLedger's real
/api/voice/audio pipeline and prints what Wispr returned and what the ledger did with it.

    python scripts/wispr_smoke_test.py recording.wav [lang]      # lang defaults to hi-IN

Requires WISPR_API_KEY in .env (or the environment) and a 16 kHz mono WAV (the app's own mic
recorder produces this). For this run only:
  * Gemini and Sarvam are disabled, so Wispr is the only paid call (exactly one request);
  * a throwaway SQLite database is used, never DATABASE_URL;
  * the API key is never printed.
"""
import json
import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    wav_path = Path(sys.argv[1])
    lang = sys.argv[2] if len(sys.argv) > 2 else "hi-IN"
    audio = wav_path.read_bytes()
    if audio[:4] != b"RIFF" or audio[8:12] != b"WAVE":
        print("Not a WAV file.")
        return 2
    rate = int.from_bytes(audio[24:28], "little")
    if rate != 16000:
        print(f"Warning: sample rate is {rate} Hz; Wispr expects 16 kHz.")

    tmp_db = Path(tempfile.mkdtemp(prefix="wispr-smoke-")) / "smoke.db"
    os.environ.update({
        "GEMINI_API_KEY": "", "SARVAM_API_KEY": "", "BOLILEDGER_USE_SQLITE": "1",
        "SQLITE_PATH": str(tmp_db), "APP_ENV": "development", "CORS_ORIGINS": "",
    })
    os.environ.pop("BOLILEDGER_DISABLE_AI", None)
    sys.path.insert(0, str(ROOT))

    from fastapi.testclient import TestClient

    from backend import ai_voice
    from backend.database import init_db
    from backend.main import app

    if not ai_voice.ai_capabilities()["wispr_enabled"]:
        print("WISPR_API_KEY is not set (checked .env and the environment). Nothing was sent.")
        return 1

    real_post = ai_voice.httpx.post
    calls = []

    def one_wispr_call(url, json=None, headers=None, timeout=None):
        if "wisprflow.ai" not in url or calls:
            raise RuntimeError(f"Blocked unexpected outbound call to {url}")
        started = time.perf_counter()
        resp = real_post(url, json=json, headers=headers, timeout=timeout)
        try:
            body = resp.json()
        except ValueError:
            body = {"non_json_body": resp.text[:300]}
        calls.append({"status": resp.status_code, "seconds": round(time.perf_counter() - started, 2),
                      "languages": json["language"], "dictionary_terms": len(json["context"]["dictionary_context"]),
                      "response": body})
        return resp

    ai_voice.httpx.post = one_wispr_call
    init_db()
    r = TestClient(app).post(
        "/api/voice/audio",
        data={"lang": lang, "mandi_id": "default"},
        files={"file": (wav_path.name, audio, "audio/wav")},
    )

    print("Wispr request:", json.dumps(calls, indent=2, ensure_ascii=False))
    print(f"\nBoliLedger HTTP {r.status_code}")
    data = r.json()
    if r.status_code != 200:
        print(data)
        return 1
    parsed, lot = data["parsed"], data["lot"] or {}
    print(json.dumps({
        "provider": parsed.get("provider"),
        "stage": parsed.get("stage"),
        "transcript": parsed.get("raw_transcript"),
        "review_flags": [a.get("reason") for a in parsed.get("anomalies", [])],
        "lot": {k: lot.get(k) for k in ("lot_id", "state", "farmer_name", "crop_name", "buyer_name", "rate_per_qtl")},
        "reply": data.get("tts_text"),
    }, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
