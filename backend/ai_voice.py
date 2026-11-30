import base64
import json
import os
from typing import Any, Dict, Optional

import httpx

from .nlp_engine import apply_safety_gates, normalize_indian_numbers, parse_utterance

GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash")
GEMINI_URL = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent"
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


def _gemini_payload_to_result(
    parsed_json: Dict[str, Any],
    fallback_transcript: str,
    registry: Dict[str, Any],
    existing_lots: Dict[int, Dict[str, Any]],
    provider: str,
) -> Dict[str, Any]:
    raw_text = (parsed_json.get("transcript") or fallback_transcript or "").strip()
    stage = str(parsed_json.get("stage", "BOLI")).upper()
    if stage not in ("BOLI", "TULAI", "CONFIRM", "QUERY", "UNCLEAR"):
        stage = "UNCLEAR"

    raw_lot_id = parsed_json.get("lot_id")
    lot_id: Optional[int] = int(raw_lot_id) if raw_lot_id not in (None, "", 0) else None
    raw_confs = parsed_json.get("confidences") or {}

    if stage == "CONFIRM":
        flagged = [lid for lid, l in existing_lots.items() if l.get("state") == "REVIEW_FLAGGED"]
        target_id = lot_id if (lot_id in existing_lots) else (flagged[0] if flagged else None)
        return {
            "stage": "CONFIRM",
            "raw_transcript": raw_text,
            "normalized_transcript": normalize_indian_numbers(raw_text),
            "slots": {"lot_id": target_id, "confirmed_value": parsed_json.get("confirmed_value")},
            "confidences": {"lot_id": 0.96 if target_id else 0.30},
            "overall_confidence": 0.96 if target_id else 0.40,
            "anomalies": [],
            "requires_review": False,
            "provider": provider,
        }

    if stage == "QUERY":
        return {
            "stage": "QUERY",
            "raw_transcript": raw_text,
            "normalized_transcript": normalize_indian_numbers(raw_text),
            "slots": {"lot_id": lot_id},
            "confidences": {"lot_id": float(raw_confs.get("lot_id", 0.9 if lot_id else 0.5))},
            "overall_confidence": 0.95 if lot_id else 0.70,
            "anomalies": [],
            "requires_review": False,
            "provider": provider,
        }

    farmer_in = (parsed_json.get("farmer_name") or "").strip()
    crop_in = (parsed_json.get("crop_name") or "").strip()

    if stage == "UNCLEAR" or (
        lot_id is None and not (stage == "BOLI" and farmer_in and crop_in)
    ):
        return {
            "stage": "UNCLEAR",
            "raw_transcript": raw_text,
            "normalized_transcript": normalize_indian_numbers(raw_text),
            "slots": {"lot_id": lot_id},
            "confidences": {"lot_id": 0.0},
            "overall_confidence": 0.4,
            "anomalies": [],
            "requires_review": False,
            "provider": provider,
        }

    if lot_id is None:
        lot_id = (max(existing_lots.keys()) + 1) if existing_lots else 1

    existing = existing_lots.get(lot_id, {})

    if stage == "BOLI":
        farmer_name = (farmer_in or existing.get("farmer_name") or "").strip()
        crop_name = (crop_in or existing.get("crop_name") or "").strip()
        buyer_name = (parsed_json.get("buyer_name") or "").strip()
        rate = float(parsed_json.get("rate_per_qtl") or 0.0)
        slots = {
            "lot_id": lot_id,
            "farmer_name": farmer_name,
            "crop_name": crop_name,
            "buyer_name": buyer_name,
            "rate_per_qtl": rate,
        }
        confs = {
            "lot_id": float(raw_confs.get("lot_id", 0.96)),
            "farmer_name": float(raw_confs.get("farmer_name", 0.95 if farmer_name else 0.40)),
            "crop_name": float(raw_confs.get("crop_name", 0.95 if crop_name else 0.40)),
            "buyer_name": float(raw_confs.get("buyer_name", 0.95 if buyer_name else 0.40)),
            "rate_per_qtl": float(raw_confs.get("rate_per_qtl", 0.95 if rate > 0 else 0.30)),
        }
    else:
        bags = int(parsed_json.get("bags") or 0)
        net_qtl = float(parsed_json.get("net_weight_qtl") or 0.0)
        ded_kg = float(parsed_json.get("deduction_kg") or 0.0)
        slots = {
            "lot_id": lot_id,
            "bags": bags,
            "net_weight_qtl": net_qtl,
            "deduction_kg": ded_kg,
        }
        confs = {
            "lot_id": float(raw_confs.get("lot_id", 0.96)),
            "bags": float(raw_confs.get("bags", 0.95 if bags > 0 else 0.50)),
            "net_weight_qtl": float(raw_confs.get("net_weight_qtl", 0.95 if net_qtl > 0 else 0.35)),
            "deduction_kg": 0.95,
        }

    return apply_safety_gates(
        stage=stage,
        slots=slots,
        confidences=confs,
        registry=registry,
        raw_transcript=raw_text,
        normalized_transcript=normalize_indian_numbers(raw_text),
        provider=provider,
    )


def _call_gemini(parts: list) -> Optional[Dict[str, Any]]:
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
    primary = os.getenv("GEMINI_MODEL", "gemini-3.5-flash")
    models = list(dict.fromkeys([primary, "gemini-3.1-flash-lite"]))
    for model in models:
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
            resp = httpx.post(url, json=body, timeout=20.0)
            if resp.status_code == 200:
                data = resp.json()
                text = data["candidates"][0]["content"]["parts"][0]["text"]
                return json.loads(text)
            if resp.status_code not in (404, 429, 503):
                return None
        except Exception:
            continue
    return None


def _call_wispr_stt(audio_bytes: bytes, lang: str, registry: Dict[str, Any]) -> Optional[str]:
    api_key = os.getenv("WISPR_API_KEY", "").strip()
    if not api_key or os.getenv("BOLILEDGER_DISABLE_AI") == "1":
        return None
    iso_lang = lang.split("-")[0].lower() if lang else "hi"
    names = [
        item["canonical_name"]
        for k in ("FARMER", "BUYER", "CROP")
        for item in registry.get(k, [])
    ][:30]
    payload = {
        "audio": base64.b64encode(audio_bytes).decode("ascii"),
        "language": [iso_lang],
        "context": {
            "before_text": "APMC mandi names: " + ", ".join(names) + ". ",
            "after_text": "",
        },
    }
    try:
        resp = httpx.post(
            WISPR_REST_URL,
            json=payload,
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            timeout=15.0,
        )
        if resp.status_code != 200:
            return None
        return (resp.json().get("text") or "").strip() or None
    except Exception:
        return None


def parse_text_smart(
    transcript: str,
    lang: str,
    registry: Dict[str, Any],
    existing_lots: Dict[int, Dict[str, Any]],
) -> Dict[str, Any]:
    """Use Gemini 2.5 Flash for general multilingual extraction, with deterministic local fallback."""
    if ai_capabilities()["gemini_enabled"]:
        prompt = _build_extraction_prompt(lang, registry, existing_lots, transcript=transcript)
        gemini_json = _call_gemini([{"text": prompt}])
        if gemini_json:
            return _gemini_payload_to_result(gemini_json, transcript, registry, existing_lots, provider="gemini")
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
    2. Otherwise use Gemini 2.5 Flash multimodal audio directly.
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
        ])
        if gemini_json and gemini_json.get("transcript"):
            return _gemini_payload_to_result(gemini_json, gemini_json["transcript"], registry, existing_lots, provider="gemini-audio")

    caps = ai_capabilities()
    if not caps["wispr_enabled"] and not caps["gemini_enabled"]:
        raise RuntimeError("Cloud audio API key not set (set GEMINI_API_KEY or WISPR_API_KEY, or use text/browser mic input).")
    raise RuntimeError("No cloud audio API succeeded. Check GEMINI_API_KEY or WISPR_API_KEY.")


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
