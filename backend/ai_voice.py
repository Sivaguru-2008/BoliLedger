import base64
import json
import logging
import os
import re
import threading
import time
from typing import Any, Dict, Optional, Tuple

import httpx

from .nlp_engine import (
    apply_safety_gates,
    build_confirm_result,
    match_registry_entity,
    normalize_indian_numbers,
    parse_utterance,
    unclear_result,
)

log = logging.getLogger("boliledger")

WISPR_REST_URL = "https://platform-api.wisprflow.ai/api/v1/dash/api"


def ai_capabilities() -> Dict[str, bool]:
    disabled = os.getenv("BOLILEDGER_DISABLE_AI") == "1"
    return {
        "gemini_enabled": bool(os.getenv("GEMINI_API_KEY", "").strip()) and not disabled,
        "wispr_enabled": bool(os.getenv("WISPR_API_KEY", "").strip()) and not disabled,
        "sarvam_enabled": bool(os.getenv("SARVAM_API_KEY", "").strip()) and not disabled,
    }


def _build_extraction_prompt(
    lang: str,
    registry: Dict[str, Any],
    existing_lots: Dict[int, Dict[str, Any]],
    transcript: Optional[str] = None,
) -> str:
    farmers = [
        {"name": f["canonical_name"], "hi": f.get("hindi_name", ""), "ta": f.get("tamil_name", ""), "aliases": f.get("aliases", [])}
        for f in registry.get("FARMER", [])
    ]
    buyers = [
        {"name": b["canonical_name"], "hi": b.get("hindi_name", ""), "ta": b.get("tamil_name", ""), "aliases": b.get("aliases", [])}
        for b in registry.get("BUYER", [])
    ]
    crops = [
        {"name": c["canonical_name"], "hi": c.get("hindi_name", ""), "ta": c.get("tamil_name", ""), "aliases": c.get("aliases", [])}
        for c in registry.get("CROP", [])
    ]
    lots_brief = [
        {"lot_id": lid, "farmer_name": l.get("farmer_name"), "crop_name": l.get("crop_name"), "state": l.get("state")}
        for lid, l in existing_lots.items()
    ]

    task_line = (
        f'Extract structured mandi auction/weighment data from this utterance (language hint: {lang}):\n"{transcript}"'
        if transcript is not None
        else f"Transcribe the attached mandi audio (language hint: {lang}; may be Hindi, Tamil, Hinglish, Tanglish, Marathi, or English) and extract structured mandi auction/weighment data."
    )

    return f"""You are BoliLedger AI for Indian agricultural APMC mandis.
{task_line}

Active Mandi Registry (map spoken names to the exact canonical "name" whenever reasonably matched, otherwise keep the spoken name):
- Farmers: {json.dumps(farmers, ensure_ascii=False)}
- Buyers: {json.dumps(buyers, ensure_ascii=False)}
- Crops: {json.dumps(crops, ensure_ascii=False)}
- Existing Lots: {json.dumps(lots_brief, ensure_ascii=False)}

Rules:
1. "stage" is:
   - "BOLI": recording a live auction bid / rate / buyer for a lot
   - "TULAI": recording weighment (bags, quintals, kilos, gross/tare, deduction/cut) for a lot
   - "CONFIRM": short confirmation for a REVIEW_FLAGGED lot (e.g. "haan 2200", "yes", "ஆமாம் 2200", "confirm 2200", "हो 2200")
   - "QUERY": asking a question about a lot's status, rate, weight, or settlement total
   - "UNCLEAR": unrelated chatter or incomplete speech that is not an auction/weighment/confirm/query
2. Set "lot_id" to null if NO lot number was spoken and it cannot be uniquely matched from Existing Lots by farmer name. Never invent a lot_id.
3. Convert ALL Indian spoken numbers (Hindi/Hinglish/Marathi/Tamil/Tanglish) into standard numbers.
4. Unit conversions:
   - If rate is per kg (e.g. "22 per kg" or "22 rupaye kilo"), multiply by 100 for rate_per_qtl (2200).
   - If rate is per man (20kg, e.g. "440 rupaye man"), multiply by 5 for rate_per_qtl (2200).
   - Never auto-correct an anomalous quintal rate (e.g. if user said 22000 per quintal, return 22000).
5. For TULAI, combine quintal + kilo properly (e.g. 21 quintal 35 kilo -> 21.35), or if gross & tare are spoken (e.g. gross 25, tare 3.5), set net_weight_qtl = gross - tare (21.5).
6. If farmer_name or crop_name is omitted in BOLI, fall back to Existing Lots for that lot_id if present.
7. Return ONLY valid JSON matching this exact schema:
{{
  "transcript": "<transcribed or original text>",
  "stage": "BOLI" | "TULAI" | "CONFIRM" | "QUERY" | "UNCLEAR",
  "lot_id": <integer or null>,
  "confirmed_value": <number or string or null>,
  "farmer_name": "<string>",
  "crop_name": "<string>",
  "buyer_name": "<string>",
  "rate_per_qtl": <number>,
  "bags": <integer>,
  "net_weight_qtl": <number>,
  "deduction_kg": <number>,
  "confidences": {{
    "lot_id": <0.0-1.0>,
    "farmer_name": <0.0-1.0>,
    "crop_name": <0.0-1.0>,
    "buyer_name": <0.0-1.0>,
    "rate_per_qtl": <0.0-1.0>,
    "bags": <0.0-1.0>,
    "net_weight_qtl": <0.0-1.0>
  }}
}}"""


_NUMERIC_TEXT = re.compile(r"^\d+(?:\.\d+)?$")


def _to_float(value: Any) -> float:
    """Coerce an LLM-provided number (2200, "2200", "2,200", "₹2200", "Rs 2200") to float.

    Anything else (lists, dicts, words, negative numbers, NaN) gives 0.0, which the safety
    gate then treats as "not heard".
    """
    if isinstance(value, bool) or value is None:
        return 0.0
    if isinstance(value, (int, float)):
        return float(value) if 0 <= value < float("inf") else 0.0
    if not isinstance(value, str):
        return 0.0
    cleaned = re.sub(r"(?i)^(rs\.?|₹)\s*", "", value.strip()).replace(",", "").strip()
    return float(cleaned) if _NUMERIC_TEXT.match(cleaned) else 0.0


def _to_lot_id(value: Any) -> Optional[int]:
    """None when the model reports no lot; ValueError when it reports something unusable."""
    if value in (None, "", 0, "0", "null"):
        return None
    num = _to_float(value)
    if num <= 0 or num != int(num):
        raise ValueError("unusable lot_id from model")
    return int(num)


def _canonicalize(name: str, entities: list) -> Tuple[str, float]:
    """Map an LLM-provided name onto the registry deterministically.

    Returns (canonical_name, confidence). Exact canonical/alias matches score 0.98, fuzzy
    matches use the same matcher as the local engine; names that do not match any registry
    entry are returned unchanged with confidence 0.40 so the safety gate flags them.
    The LLM's own confidence numbers are not used for this decision.
    """
    clean = (name or "").strip()
    if not clean:
        return "", 0.0
    low = clean.lower()
    for ent in entities:
        names = [ent["canonical_name"]] + list(ent.get("aliases") or [])
        if any(low == str(n).strip().lower() for n in names):
            return ent["canonical_name"], 0.98
    ent, score = match_registry_entity(clean, entities)
    if ent is not None and score >= 0.85:
        return ent["canonical_name"], float(score)
    return clean, 0.40


def _gemini_payload_to_result(
    parsed_json: Dict[str, Any],
    fallback_transcript: str,
    registry: Dict[str, Any],
    existing_lots: Dict[int, Dict[str, Any]],
    provider: str,
) -> Dict[str, Any]:
    """Turn Gemini's JSON into the same result shape as the local parser.

    Gemini is used for transcription and slot extraction only. Everything that affects
    money is re-validated here: names are re-matched against the registry, numbers are
    coerced and range-checked by the same deterministic safety gate as local parsing.
    """
    if not isinstance(parsed_json, dict):
        raise ValueError("Gemini response is not a JSON object")
    raw_text = str(parsed_json.get("transcript") or fallback_transcript or "").strip()
    normalized = normalize_indian_numbers(raw_text)
    stage = str(parsed_json.get("stage", "UNCLEAR")).upper()
    if stage not in ("BOLI", "TULAI", "CONFIRM", "QUERY", "UNCLEAR"):
        stage = "UNCLEAR"

    lot_id = _to_lot_id(parsed_json.get("lot_id"))

    if stage == "CONFIRM":
        raw_val = parsed_json.get("confirmed_value")
        confirmed = _to_float(raw_val) if raw_val not in (None, "") else None
        return build_confirm_result(raw_text, normalized, lot_id, confirmed or None, existing_lots, provider)

    if stage == "QUERY":
        return {
            "stage": "QUERY",
            "raw_transcript": raw_text,
            "normalized_transcript": normalized,
            "slots": {"lot_id": lot_id if lot_id in existing_lots else None},
            "confidences": {"lot_id": 0.9 if lot_id in existing_lots else 0.5},
            "overall_confidence": 0.95 if lot_id in existing_lots else 0.70,
            "anomalies": [],
            "requires_review": False,
            "provider": provider,
        }

    farmer_name, f_conf = _canonicalize(str(parsed_json.get("farmer_name") or ""), registry.get("FARMER", []))
    crop_name, c_conf = _canonicalize(str(parsed_json.get("crop_name") or ""), registry.get("CROP", []))
    farmer_known = f_conf >= 0.85
    crop_known = c_conf >= 0.85

    if stage == "UNCLEAR" or (lot_id is None and not (stage == "BOLI" and farmer_known and crop_known)):
        return unclear_result(raw_text, normalized, lot_id, provider)
    if lot_id is not None and lot_id not in existing_lots and (stage == "TULAI" or not (farmer_known and crop_known)):
        return unclear_result(raw_text, normalized, lot_id, provider, reason="lot_not_found")

    if lot_id is None:
        lot_id = (max(existing_lots.keys()) + 1) if existing_lots else 1

    existing = existing_lots.get(lot_id, {})

    if stage == "BOLI":
        buyer_name, b_conf = _canonicalize(str(parsed_json.get("buyer_name") or ""), registry.get("BUYER", []))
        rate = _to_float(parsed_json.get("rate_per_qtl"))
        slots = {
            "lot_id": lot_id,
            "farmer_name": farmer_name or existing.get("farmer_name", ""),
            "crop_name": crop_name or existing.get("crop_name", ""),
            "buyer_name": buyer_name,
            "rate_per_qtl": rate,
        }
        confs = {
            "lot_id": 0.96,
            "farmer_name": f_conf if farmer_name else (0.95 if existing.get("farmer_name") else 0.40),
            "crop_name": c_conf if crop_name else (0.95 if existing.get("crop_name") else 0.40),
            "buyer_name": b_conf,
            "rate_per_qtl": 0.95 if rate > 0 else 0.30,
        }
    else:
        bags = int(_to_float(parsed_json.get("bags")))
        net_qtl = _to_float(parsed_json.get("net_weight_qtl"))
        ded_kg = _to_float(parsed_json.get("deduction_kg"))
        slots = {
            "lot_id": lot_id,
            "bags": bags,
            "net_weight_qtl": net_qtl,
            "deduction_kg": ded_kg,
        }
        confs = {
            "lot_id": 0.96,
            "bags": 0.95 if bags > 0 else 0.50,
            "net_weight_qtl": 0.95 if net_qtl > 0 else 0.35,
            "deduction_kg": 0.95,
        }

    return apply_safety_gates(
        stage=stage,
        slots=slots,
        confidences=confs,
        registry=registry,
        raw_transcript=raw_text,
        normalized_transcript=normalized,
        provider=provider,
    )


# Default order measured on 2026-11-30 against a real key: the lite model answered in ~1-2 s
# while gemini-3.5-flash returned 503 on every attempt. Both are overridable from .env.
DEFAULT_GEMINI_MODEL = "gemini-3.1-flash-lite"
DEFAULT_GEMINI_FALLBACK_MODEL = "gemini-3.5-flash"

# Time budgets (seconds). Text has a deterministic local fallback, so it gives up quickly;
# audio has no server-side alternative, so it may wait longer but is still bounded.
GEMINI_BUDGET = {"text": (8.0, 12.0), "audio": (25.0, 40.0)}  # (per attempt, whole request)
GEMINI_COOLDOWN_SECONDS = 300.0  # skip a model this long after 429/5xx/timeout
_model_cooldown: Dict[str, float] = {}
_cooldown_lock = threading.Lock()


def _gemini_models() -> list:
    primary = os.getenv("GEMINI_MODEL", "").strip() or DEFAULT_GEMINI_MODEL
    fallback = os.getenv("GEMINI_FALLBACK_MODEL", "").strip() or DEFAULT_GEMINI_FALLBACK_MODEL
    return list(dict.fromkeys([primary, fallback]))


def _cool(model: str, seconds: float = GEMINI_COOLDOWN_SECONDS) -> None:
    with _cooldown_lock:
        _model_cooldown[model] = time.monotonic() + seconds


def _healthy(models: list) -> list:
    now = time.monotonic()
    with _cooldown_lock:
        ok = [m for m in models if _model_cooldown.get(m, 0.0) <= now]
    # Never return an empty plan: if everything is cooling down, still try the last model.
    return ok or models[-1:]


def _call_gemini(parts: list, kind: str = "text") -> Optional[Dict[str, Any]]:
    """One extraction from Gemini within a fixed time budget, or None.

    Models that are overloaded (429/5xx) or time out are skipped for a few minutes, so a
    provider outage costs one slow request instead of slowing every request. The last
    healthy model gets one retry because overload errors are often momentary.
    """
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key or os.getenv("BOLILEDGER_DISABLE_AI") == "1":
        return None
    body = {
        "contents": [{"role": "user", "parts": parts}],
        "generationConfig": {
            "temperature": 0.0,
            "responseMimeType": "application/json",
        },
    }
    per_attempt, total = GEMINI_BUDGET.get(kind, GEMINI_BUDGET["text"])
    deadline = time.monotonic() + total
    models = _gemini_models()
    healthy = _healthy(models)
    if kind == "text" and all(_model_cooldown.get(m, 0.0) > time.monotonic() for m in models):
        # Every model failed recently and text has a local fallback: answer instantly.
        return None
    for model in healthy + healthy[-1:]:
        remaining = deadline - time.monotonic()
        if remaining < 1.0:
            log.warning("Gemini %s budget of %.0f s used up", kind, total)
            break
        try:
            # Key goes in a header, not the URL, so it never appears in request logs.
            resp = httpx.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                json=body,
                headers={"x-goog-api-key": api_key},
                timeout=min(per_attempt, remaining),
            )
        except httpx.TimeoutException:
            log.warning("Gemini model %s timed out; skipping it for %.0f s", model, GEMINI_COOLDOWN_SECONDS)
            _cool(model)
            continue
        except httpx.HTTPError as exc:
            log.warning("Gemini call to %s failed: %s", model, type(exc).__name__)
            continue
        if resp.status_code == 200:
            try:
                text = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
                parsed = json.loads(text)
            except (KeyError, IndexError, ValueError, TypeError) as exc:
                log.warning("Gemini model %s returned an unusable body: %s", model, type(exc).__name__)
                continue
            return parsed if isinstance(parsed, dict) else None
        log.warning("Gemini model %s returned HTTP %s", model, resp.status_code)
        if resp.status_code in (429, 500, 502, 503, 504):
            _cool(model)
            continue
        if resp.status_code == 404:  # model name not available to this key
            _cool(model, 3600.0)
            continue
        return None  # 400/401/403: configuration problem; retrying will not help
    return None


WISPR_MAX_DICTIONARY = 150


def _wispr_vocabulary(registry: Dict[str, Any]) -> list:
    """Today's registry names in every script, so Wispr spells mandi names the way the
    registry does ("Ramesh Patidar", "Mahalaxmi Onion Exports", "கோதுமை")."""
    words: list = []
    for kind in ("FARMER", "BUYER", "CROP"):
        for item in registry.get(kind, []):
            for name in [item.get("canonical_name"), item.get("hindi_name"), item.get("tamil_name")] + list(item.get("aliases") or [])[:3]:
                name = (name or "").strip()
                if name:
                    words.append(name)
    words += ["Lot", "quintal", "kilo", "katte", "bags", "rupaye", "Boli", "Tulai", "Kisan Patti"]
    return list(dict.fromkeys(words))[:WISPR_MAX_DICTIONARY]


def _wispr_languages(lang: str) -> list:
    """One language forces it; mandi speech mixes English words (lot, quintal, traders) into
    Hindi, Marathi and Tamil, so non-English requests allow English as well."""
    iso = (lang or "hi").split("-")[0].lower()
    return ["en"] if iso == "en" else [iso, "en"]


def build_wispr_payload(audio_bytes: bytes, lang: str, registry: Dict[str, Any]) -> Dict[str, Any]:
    """Request body for POST /api/v1/dash/api as documented at
    https://api-docs.wisprflow.ai/request_schema (base64 16 kHz WAV + context object)."""
    return {
        "audio": base64.b64encode(audio_bytes).decode("ascii"),
        "language": _wispr_languages(lang),
        "context": {
            "app": {"name": "BoliLedger", "type": "other"},
            "dictionary_context": _wispr_vocabulary(registry),
            "textbox_contents": {"before_text": "", "selected_text": "", "after_text": ""},
            "content_text": (
                "Agricultural mandi auction ledger. Utterances name a lot number, farmer, crop, "
                "rate in rupees per quintal and buyer, or a weighment in bags, quintals and kilos. "
                "Example: Lot 14, Ramesh Patidar, gehu, 2240 rupaye, Gupta Traders."
            ),
        },
    }


def _call_wispr_stt(audio_bytes: bytes, lang: str, registry: Dict[str, Any]) -> Optional[str]:
    api_key = os.getenv("WISPR_API_KEY", "").strip()
    if not api_key or os.getenv("BOLILEDGER_DISABLE_AI") == "1":
        return None
    try:
        resp = httpx.post(
            WISPR_REST_URL,
            json=build_wispr_payload(audio_bytes, lang, registry),
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            timeout=20.0,
        )
    except httpx.HTTPError as exc:
        log.warning("Wispr transcription request failed: %s", type(exc).__name__)
        return None
    if resp.status_code != 200:
        try:
            detail = str(resp.json().get("detail", ""))[:200]
        except ValueError:
            detail = ""
        log.warning("Wispr transcription returned HTTP %s %s", resp.status_code, detail)
        return None
    try:
        return (resp.json().get("text") or "").strip() or None
    except (ValueError, AttributeError):
        log.warning("Wispr transcription returned a non-JSON body")
        return None


def parse_text_smart(
    transcript: str,
    lang: str,
    registry: Dict[str, Any],
    existing_lots: Dict[int, Dict[str, Any]],
) -> Dict[str, Any]:
    """Gemini extraction when configured, re-validated deterministically; local parser otherwise
    or whenever Gemini is unavailable or returns something unusable."""
    if ai_capabilities()["gemini_enabled"]:
        prompt = _build_extraction_prompt(lang, registry, existing_lots, transcript=transcript)
        gemini_json = _call_gemini([{"text": prompt}])
        if gemini_json:
            try:
                return _gemini_payload_to_result(gemini_json, transcript, registry, existing_lots, provider="gemini")
            except (ValueError, TypeError, KeyError) as exc:
                log.warning("Discarding malformed Gemini extraction: %s", type(exc).__name__)
    return parse_utterance(transcript, registry, existing_lots)


def parse_audio_smart(
    audio_bytes: bytes,
    mime_type: str,
    lang: str,
    registry: Dict[str, Any],
    existing_lots: Dict[int, Dict[str, Any]],
) -> Dict[str, Any]:
    """
    Transcribe and extract mandi slots from recorded audio:
    1. If WISPR_API_KEY is configured, use Wispr Flow API for context-biased STT -> smart extraction.
    2. Otherwise send the audio to Gemini (multimodal) for transcription + extraction.
    Raises RuntimeError when no cloud provider is configured or none succeeds; there is
    no local speech-to-text on the server.
    """
    if ai_capabilities()["wispr_enabled"]:
        wispr_text = _call_wispr_stt(audio_bytes, lang, registry)
        if wispr_text:
            res = parse_text_smart(wispr_text, lang, registry, existing_lots)
            res["provider"] = "wispr+" + res.get("provider", "local")
            return res

    if ai_capabilities()["gemini_enabled"]:
        prompt = _build_extraction_prompt(lang, registry, existing_lots, transcript=None)
        audio_b64 = base64.b64encode(audio_bytes).decode("ascii")
        gemini_json = _call_gemini([
            {"text": prompt},
            {"inline_data": {"mime_type": mime_type or "audio/wav", "data": audio_b64}},
        ], kind="audio")
        if gemini_json and gemini_json.get("transcript"):
            try:
                return _gemini_payload_to_result(
                    gemini_json, str(gemini_json["transcript"]), registry, existing_lots, provider="gemini-audio"
                )
            except (ValueError, TypeError, KeyError) as exc:
                log.warning("Malformed Gemini audio extraction (%s); using its transcript locally", type(exc).__name__)
                res = parse_utterance(str(gemini_json["transcript"]), registry, existing_lots)
                res["provider"] = "gemini-audio-transcript+local"
                return res

    caps = ai_capabilities()
    if not caps["wispr_enabled"] and not caps["gemini_enabled"]:
        raise RuntimeError("Cloud audio API key not set (set GEMINI_API_KEY or WISPR_API_KEY, or use text/browser mic input).")
    raise RuntimeError(
        "Cloud speech service is busy or unreachable, so nothing was saved. "
        "Type the command, or try the microphone again in a minute."
    )


def synthesize_tts_sarvam(text: str, lang: str = "hi-IN") -> Optional[str]:
    """Optional cloud regional TTS using Sarvam AI Bulbul; returns base64 WAV if configured."""
    api_key = os.getenv("SARVAM_API_KEY", "").strip()
    if not api_key or not text or os.getenv("BOLILEDGER_DISABLE_AI") == "1":
        return None
    target_lang = lang if lang in ("hi-IN", "ta-IN", "mr-IN", "en-IN") else "hi-IN"
    try:
        resp = httpx.post(
            "https://api.sarvam.ai/text-to-speech",
            headers={"api-subscription-key": api_key, "Content-Type": "application/json"},
            json={
                "inputs": [text[:300]],
                "target_language_code": target_lang,
                "speaker": "meera",
                "model": "bulbul:v1",
            },
            timeout=10.0,
        )
        if resp.status_code != 200:
            return None
        audios = resp.json().get("audios") or []
        return audios[0] if audios else None
    except Exception:
        return None
