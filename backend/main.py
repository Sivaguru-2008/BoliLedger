import csv
import io
import json
import logging
import os
import re
import threading
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Deque, Dict, List, Optional, Tuple

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .ai_voice import ai_capabilities, parse_audio_smart, parse_text_smart, synthesize_tts_sarvam
from .config import cors_origins, is_production, max_audio_bytes, validate_config
from .database import (
    DEFAULT_MANDI_ID,
    DatabaseUnavailable,
    WorkspaceNotFound,
    add_registry_item,
    create_lot,
    delete_lot,
    delete_registry_item,
    ensure_workspace,
    fetch_lot,
    fetch_lots,
    fetch_registry,
    fetch_settings,
    fetch_voice_events,
    get_conn,
    hash_pin,
    init_db,
    is_postgres,
    list_workspaces,
    make_workspace_token,
    seed_lots,
    seed_registry,
    split_lot,
    update_settings,
    verify_pin,
    verify_workspace_token,
    workspace_exists,
)
from .nlp_engine import rate_anomaly
from .settlement import (
    SettlementInputError,
    build_whatsapp_patti_text,
    compute_settlement,
    generate_tally_xml,
)

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
log = logging.getLogger("boliledger")
# httpx logs every request URL at INFO; keep outbound provider calls out of the logs.
logging.getLogger("httpx").setLevel(logging.WARNING)

FINALIZED = "FINALIZED"
REVIEW_FLAGGED = "REVIEW_FLAGGED"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    validate_config()
    init_db()
    yield


app = FastAPI(title="BoliLedger API", version="3.2.0", lifespan=lifespan)

# The UI is served from this same origin, so CORS is only needed for other front-ends.
_origins = cors_origins()
if _origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=_origins,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Content-Type", "X-Mandi-Token", "X-Mandi-Id"],
    )

CSP = "; ".join([
    "default-src 'self'",
    "script-src 'self' blob:",
    "style-src 'self' https://fonts.googleapis.com",
    "font-src https://fonts.gstatic.com",
    "img-src 'self' data:",
    "media-src 'self' data: blob:",
    "connect-src 'self'",
    "frame-ancestors 'none'",
    "base-uri 'self'",
    "form-action 'self'",
])


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Permissions-Policy", "microphone=(self), camera=(), geolocation=()")
    # CSP for the app's own page and assets (FastAPI's /docs loads Swagger UI from a CDN).
    if request.url.path == "/" or request.url.path.startswith("/static/"):
        response.headers.setdefault("Content-Security-Policy", CSP)
    return response


@app.exception_handler(DatabaseUnavailable)
async def _db_unavailable(_request: Request, exc: DatabaseUnavailable):
    return JSONResponse(status_code=503, content={"detail": str(exc)})


@app.exception_handler(WorkspaceNotFound)
async def _workspace_missing(_request: Request, exc: WorkspaceNotFound):
    return JSONResponse(status_code=404, content={"detail": f"Workspace '{exc.args[0]}' not found."})


@app.exception_handler(SettlementInputError)
async def _bad_settlement(_request: Request, exc: SettlementInputError):
    return JSONResponse(status_code=400, content={"detail": str(exc)})


@app.exception_handler(Exception)
async def _unexpected(request: Request, exc: Exception):
    log.exception("Unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(status_code=500, content={"detail": "Internal server error."})


FRONTEND_DIR = Path(__file__).parent.parent / "frontend"

# ---------------------------------------------------------------------------
# Request models (validation happens here, before any business logic)
# ---------------------------------------------------------------------------
Lang = Field("hi-IN", max_length=10)
MandiIdField = Field(None, max_length=60)


class VoiceInput(BaseModel):
    transcript: str = Field(..., min_length=1, max_length=1000)
    lang: str = Lang
    mandi_id: Optional[str] = MandiIdField


class OverrideInput(BaseModel):
    lot_id: int = Field(..., ge=1)
    field: str
    value: str = Field(..., min_length=1, max_length=120)
    lang: str = Lang
    mandi_id: Optional[str] = MandiIdField


class WorkspaceCreateInput(BaseModel):
    mandi_id: str = Field(..., min_length=1, max_length=60)
    display_name: Optional[str] = Field(None, max_length=80)
    load_sample: bool = True
    pin: Optional[str] = Field(None, max_length=12)


class WorkspaceUnlockInput(BaseModel):
    mandi_id: str = Field(..., min_length=1, max_length=60)
    pin: str = Field(..., min_length=1, max_length=12)


class SettingsInput(BaseModel):
    display_name: str = Field(..., min_length=1, max_length=80)
    apmc_fee_pct: float = Field(1.5, ge=0, le=100)
    rdf_cess_pct: float = Field(0.5, ge=0, le=100)
    aadat_pct: float = Field(2.0, ge=0, le=100)
    hamali_per_bag: float = Field(8.0, ge=0, le=10000)
    tulai_per_bag: float = Field(4.0, ge=0, le=10000)
    apply_gst_on_aadat: bool = True
    pin: Optional[str] = Field(None, max_length=12)
    clear_pin: bool = False


class RegistryCreateInput(BaseModel):
    entity_type: str  # FARMER | BUYER | CROP
    canonical_name: str = Field(..., min_length=1, max_length=120)
    hindi_name: str = Field("", max_length=120)
    tamil_name: str = Field("", max_length=120)
    aliases: List[str] = Field(default_factory=list, max_length=50)
    phone: str = Field("", max_length=20)
    modal_min: float = Field(0.0, ge=0, le=10_000_000)
    modal_max: float = Field(0.0, ge=0, le=10_000_000)


class LotCreateInput(BaseModel):
    lot_id: Optional[int] = Field(None, ge=1, le=10_000_000)
    farmer_name: str = Field(..., min_length=1, max_length=120)
    farmer_phone: str = Field("", max_length=20)
    crop_name: str = Field(..., min_length=1, max_length=120)
    bags: int = Field(0, ge=0, le=100_000)


class LotUpdateInput(BaseModel):
    farmer_name: Optional[str] = Field(None, min_length=1, max_length=120)
    crop_name: Optional[str] = Field(None, min_length=1, max_length=120)
    buyer_name: Optional[str] = Field(None, max_length=120)
    rate_per_qtl: Optional[float] = Field(None, ge=0, le=10_000_000)
    bags: Optional[int] = Field(None, ge=0, le=100_000)
    net_weight_qtl: Optional[float] = Field(None, ge=0, le=100_000)
    deduction_kg: Optional[float] = Field(None, ge=0, le=10_000_000)


class SplitLotInput(BaseModel):
    split_bags: int = Field(..., ge=1, le=100_000)
    new_lot_id: Optional[int] = Field(None, ge=1, le=10_000_000)


class TtsInput(BaseModel):
    text: str = Field(..., min_length=1, max_length=300)
    lang: str = Lang
    mandi_id: Optional[str] = MandiIdField


# ---------------------------------------------------------------------------
# Workspace resolution, authentication and PIN throttling
# ---------------------------------------------------------------------------
def _clean_mandi_id(raw: Optional[str]) -> str:
    if not raw or not raw.strip():
        return DEFAULT_MANDI_ID
    cleaned = re.sub(r"[^a-zA-Z0-9_-]", "-", raw.strip().lower()).strip("-")[:40]
    return cleaned or DEFAULT_MANDI_ID


def _resolve_mandi(request: Request, explicit: Optional[str] = None) -> str:
    return _clean_mandi_id(
        explicit or request.query_params.get("mandi_id") or request.headers.get("X-Mandi-Id")
    )


def _extract_token(request: Request) -> str:
    # Header only: tokens in query strings end up in access logs and browser history.
    return (request.headers.get("X-Mandi-Token") or "").strip()


def _is_authorized(request: Request, mandi_id: str, pin_hash: str) -> bool:
    return not pin_hash or verify_workspace_token(mandi_id, _extract_token(request), pin_hash)


def _require_workspace_auth(request: Request, mandi_id: str) -> Dict[str, Any]:
    """Return the workspace settings (without the PIN hash) or raise 404/401."""
    s = fetch_settings(mandi_id, include_hash=True)
    pin_hash = s.pop("pin_hash", "") or ""
    if not _is_authorized(request, mandi_id, pin_hash):
        raise HTTPException(status_code=401, detail="Workspace PIN required or invalid.")
    return s


def _visible_workspaces(current: str) -> List[Dict[str, Any]]:
    """In production, do not reveal other tenants' workspace names to anonymous callers."""
    all_ws = list_workspaces()
    if not is_production():
        return all_ws
    return [w for w in all_ws if w["mandi_id"] in (current, DEFAULT_MANDI_ID)]


class _UnlockThrottle:
    """Per (client IP, workspace) failed-PIN counter. In-memory, per process."""

    def __init__(self, max_failures: int = 10, window_seconds: int = 900):
        self.max_failures = max_failures
        self.window = window_seconds
        self._failures: Dict[Tuple[str, str], Deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def _prune(self, key: Tuple[str, str], now: float) -> Deque[float]:
        q = self._failures[key]
        while q and now - q[0] > self.window:
            q.popleft()
        return q

    def retry_after(self, key: Tuple[str, str]) -> int:
        with self._lock:
            now = time.monotonic()
            q = self._prune(key, now)
            if len(q) >= self.max_failures:
                return max(1, int(self.window - (now - q[0])))
            return 0

    def fail(self, key: Tuple[str, str]) -> None:
        with self._lock:
            self._prune(key, time.monotonic()).append(time.monotonic())

    def reset(self, key: Tuple[str, str]) -> None:
        with self._lock:
            self._failures.pop(key, None)


unlock_throttle = _UnlockThrottle()


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _validate_new_pin(pin: str) -> str:
    clean = (pin or "").strip()
    if not re.fullmatch(r"\d{4,12}", clean):
        raise HTTPException(status_code=400, detail="PIN must be 4 to 12 digits.")
    return clean


# ---------------------------------------------------------------------------
# Language helpers
# ---------------------------------------------------------------------------
def _lang_bucket(lang: str, text: str = "") -> str:
    if lang.startswith("ta") or any("஀" <= ch <= "௿" for ch in text):
        return "ta"
    if lang.startswith("mr"):
        return "mr"
    if lang.startswith("en"):
        return "en"
    return "hi"


def _tts_code(bucket: str) -> str:
    return {"ta": "ta-IN", "mr": "mr-IN", "en": "en-IN"}.get(bucket, "hi-IN")


def _say(bucket: str, en: str, hi: str, ta: str, mr: str) -> str:
    return {"en": en, "hi": hi, "ta": ta, "mr": mr}[bucket]


def _speech(bucket: str, text: str) -> Dict[str, str]:
    return {"tts_hindi": text, "tts_text": text, "tts_lang": _tts_code(bucket)}


# ---------------------------------------------------------------------------
# Lot state machine. Every write to a lot goes through _write_lot so that state and
# settlement are always derived from the stored values in one place.
# ---------------------------------------------------------------------------
def _compute_with_settings(
    net_weight_qtl: float, deduction_kg: float, rate_per_qtl: float, bags: int, settings: Dict[str, Any]
) -> Dict[str, Any]:
    return compute_settlement(
        net_weight_qtl=net_weight_qtl,
        deduction_kg=deduction_kg,
        rate_per_qtl=rate_per_qtl,
        bags=bags,
        apmc_fee_pct=float(settings.get("apmc_fee_pct", 1.5)),
        rdf_cess_pct=float(settings.get("rdf_cess_pct", 0.5)),
        aadat_pct=float(settings.get("aadat_pct", 2.0)),
        hamali_per_bag=float(settings.get("hamali_per_bag", 8.0)),
        tulai_per_bag=float(settings.get("tulai_per_bag", 4.0)),
        apply_gst_on_aadat=bool(settings.get("apply_gst_on_aadat", True)),
    )


def _derive_state(lot: Dict[str, Any], anomalies: List[Dict[str, Any]], settings: Dict[str, Any]) -> Tuple[str, Dict[str, Any]]:
    """State and settlement as a pure function of the lot's values.

    No settlement is shown while a value is under review, so nobody reads a bill that is
    based on an unconfirmed rate or weight.
    """
    if anomalies:
        return REVIEW_FLAGGED, {}
    rate = float(lot.get("rate_per_qtl") or 0)
    net = float(lot.get("net_weight_qtl") or 0)
    buyer = (lot.get("buyer_name") or "").strip()
    if rate > 0 and buyer:
        if net > 0:
            settlement = _compute_with_settings(
                net, float(lot.get("deduction_kg") or 0), rate, int(lot.get("bags") or 0), settings
            )
            return "TULAI_RECONCILED", settlement
        return "AUCTION_LOCKED", {}
    return "GATE_ENTRY", {}


def _write_lot(
    cur: Any,
    mandi_id: str,
    lot: Dict[str, Any],
    changes: Dict[str, Any],
    anomalies: List[Dict[str, Any]],
    settings: Dict[str, Any],
    confidence: Optional[float] = None,
) -> None:
    merged = {**lot, **changes}
    state, settlement = _derive_state(merged, anomalies, settings)
    cur.execute(
        """UPDATE lots SET farmer_name=?, crop_name=?, buyer_name=?, rate_per_qtl=?, bags=?,
           net_weight_qtl=?, deduction_kg=?, state=?, anomaly_flags_json=?, confidence_score=?,
           settlement_json=?, updated_at=?
           WHERE lot_id=? AND mandi_id=? AND state != 'FINALIZED'""",
        (
            merged["farmer_name"],
            merged["crop_name"],
            merged.get("buyer_name") or "",
            float(merged.get("rate_per_qtl") or 0),
            int(merged.get("bags") or 0),
            float(merged.get("net_weight_qtl") or 0),
            float(merged.get("deduction_kg") or 0),
            state,
            json.dumps(anomalies, ensure_ascii=False),
            float(confidence if confidence is not None else (lot.get("confidence_score") or 1.0)),
            json.dumps(settlement),
            datetime.now().isoformat(),
            int(lot["lot_id"]),
            mandi_id,
        ),
    )
    if cur.rowcount == 0:
        raise HTTPException(status_code=409, detail=f"Lot #{lot['lot_id']} is finalized and cannot be changed.")


def _without(anomalies: List[Dict[str, Any]], *fields: str) -> List[Dict[str, Any]]:
    return [a for a in (anomalies or []) if a.get("field") not in fields]


def _get_open_lot(mandi_id: str, lot_id: int) -> Dict[str, Any]:
    lot = fetch_lot(lot_id, mandi_id)
    if not lot:
        raise HTTPException(status_code=404, detail="Lot not found")
    if lot["state"] == FINALIZED:
        raise HTTPException(status_code=409, detail=f"Lot #{lot_id} is finalized and cannot be changed.")
    return lot


def _parse_positive(value: Any, label: str) -> float:
    try:
        num = float(str(value).replace(",", "").replace("₹", "").strip())
    except ValueError:
        raise HTTPException(status_code=400, detail=f"{label} must be a number.") from None
    if not (num > 0) or num == float("inf"):
        raise HTTPException(status_code=400, detail=f"{label} must be greater than zero.")
    return num


def _apply_override(cur: Any, mandi_id: str, lot: Dict[str, Any], field: str, value: Any, settings: Dict[str, Any]) -> None:
    """Explicit human resolution of one flagged field (tap/typed confirmation)."""
    remaining = _without(lot.get("anomaly_flags"), field)
    if field == "rate_per_qtl":
        changes: Dict[str, Any] = {"rate_per_qtl": _parse_positive(value, "Rate")}
    elif field == "net_weight_qtl":
        weight = _parse_positive(value, "Weight")
        if float(lot.get("deduction_kg") or 0) >= weight * 100:
            raise HTTPException(status_code=400, detail="Weight must be greater than the recorded cut.")
        changes = {"net_weight_qtl": weight}
    elif field == "buyer_name":
        name = str(value).strip()
        if not name:
            raise HTTPException(status_code=400, detail="Buyer name is required.")
        changes = {"buyer_name": name}
    else:
        raise HTTPException(status_code=400, detail="field must be rate_per_qtl, buyer_name or net_weight_qtl")
    _write_lot(cur, mandi_id, lot, changes, remaining, settings, confidence=1.0)


# ---------------------------------------------------------------------------
# Voice result persistence (one transaction per utterance)
# ---------------------------------------------------------------------------
def _is_registry_name(name: str, entities: List[Dict[str, Any]]) -> bool:
    return any(e["canonical_name"].lower() == (name or "").strip().lower() for e in entities)


def _voice_write(cur, mandi_id, result, lots_map, settings, registry, bucket) -> Tuple[Optional[int], str]:
    slots = result["slots"]
    lot_id = int(slots["lot_id"])
    existing = lots_map.get(lot_id)

    if existing and existing["state"] == FINALIZED:
        return lot_id, _say(
            bucket,
            f"Lot {lot_id} is already finalized and cannot be changed.",
            f"Lot {lot_id} pehle hi finalize ho chuka hai, badla nahi ja sakta.",
            f"லாட் {lot_id} ஏற்கனவே இறுதி செய்யப்பட்டது, மாற்ற முடியாது.",
            f"लॉट {lot_id} आधीच निश्चित झाला आहे, बदलता येणार नाही.",
        )

    if result["stage"] == "BOLI" and existing:
        # Cross-check: a confidently heard farmer/crop that contradicts the gate entry means
        # the lot number was probably misheard. Refuse rather than bill the wrong farmer.
        confs = result.get("confidences", {})
        for field, kind in (("farmer_name", "FARMER"), ("crop_name", "CROP")):
            spoken = (slots.get(field) or "").strip()
            recorded = (existing.get(field) or "").strip()
            if (
                spoken and recorded
                and spoken.lower() != recorded.lower()
                and confs.get(field, 0) >= 0.85
                and _is_registry_name(recorded, registry.get(kind, []))
            ):
                return lot_id, _say(
                    bucket,
                    f"Lot {lot_id} is {recorded}, not {spoken}. Nothing was saved; check the lot number.",
                    f"Lot {lot_id} {recorded} ka hai, {spoken} ka nahi. Kuch save nahi hua, lot number check karein.",
                    f"லாட் {lot_id} {recorded} உடையது, {spoken} அல்ல. எதுவும் சேமிக்கப்படவில்லை; லாட் எண்ணை சரிபார்க்கவும்.",
                    f"लॉट {lot_id} {recorded} चा आहे, {spoken} चा नाही. काहीही जतन झाले नाही; लॉट नंबर तपासा.",
                )

    now = datetime.now().isoformat()
    if not existing:
        cur.execute(
            """INSERT INTO lots (mandi_id, lot_id, dheri_no, farmer_name, crop_name, state, updated_at)
               VALUES (?, ?, ?, ?, ?, 'GATE_ENTRY', ?)""",
            (mandi_id, lot_id, lot_id, slots.get("farmer_name"), slots.get("crop_name"), now),
        )
        existing = {
            "lot_id": lot_id, "farmer_name": slots.get("farmer_name"), "crop_name": slots.get("crop_name"),
            "buyer_name": "", "rate_per_qtl": 0.0, "bags": 0, "net_weight_qtl": 0.0, "deduction_kg": 0.0,
            "anomaly_flags": [], "confidence_score": 1.0,
        }

    if result["stage"] == "BOLI":
        rate = float(slots.get("rate_per_qtl") or 0)
        changes = {
            "buyer_name": slots.get("buyer_name") or existing.get("buyer_name") or "",
            # A Boli with no audible rate never wipes a rate that is already recorded.
            "rate_per_qtl": rate if rate > 0 else float(existing.get("rate_per_qtl") or 0),
        }
        anomalies = _without(existing.get("anomaly_flags"), "buyer_name", "rate_per_qtl") + result["anomalies"]
    else:  # TULAI
        weight_flagged = any(a["field"] == "net_weight_qtl" for a in result["anomalies"])
        changes = {}
        if not weight_flagged:
            changes = {
                "net_weight_qtl": float(slots.get("net_weight_qtl") or 0),
                "deduction_kg": float(slots.get("deduction_kg") or 0),
            }
        if int(slots.get("bags") or 0) > 0:
            changes["bags"] = int(slots["bags"])
        anomalies = _without(existing.get("anomaly_flags"), "net_weight_qtl") + result["anomalies"]

    _write_lot(cur, mandi_id, existing, changes, anomalies, settings, confidence=result.get("overall_confidence"))

    if result["anomalies"]:
        anom = result["anomalies"][0]
        return lot_id, _say(
            bucket, anom["reason"], anom["prompt_hindi"],
            anom.get("prompt_tamil", anom["prompt_hindi"]), anom.get("prompt_marathi", anom["prompt_hindi"]),
        )
    if anomalies:
        return lot_id, _say(
            bucket,
            f"Lot {lot_id} saved, but another value still needs review.",
            f"Lot {lot_id} save hua, lekin ek aur value review mein hai.",
            f"லாட் {lot_id} சேமிக்கப்பட்டது, ஆனால் இன்னொரு மதிப்பு சரிபார்ப்பில் உள்ளது.",
            f"लॉट {lot_id} जतन झाला, पण आणखी एक मूल्य तपासणीत आहे.",
        )
    return lot_id, ""


def _voice_confirm(cur, mandi_id, result, lots_map, settings, registry, bucket) -> Tuple[Optional[int], str]:
    slots = result["slots"]
    target = slots.get("lot_id")
    flagged = slots.get("flagged_lots") or []
    if target is None:
        if len(flagged) > 1:
            ids = ", ".join(str(x) for x in flagged)
            return None, _say(
                bucket,
                f"Lots {ids} need review. Say the lot number, for example 'Lot {flagged[0]} yes 2200'.",
                f"Lot {ids} review mein hain. Lot number boliye, jaise 'Lot {flagged[0]} haan 2200'.",
                f"லாட் {ids} சரிபார்ப்பில் உள்ளன. லாட் எண்ணைச் சொல்லுங்கள், உதா: 'லாட் {flagged[0]} ஆமாம் 2200'.",
                f"लॉट {ids} तपासणीत आहेत. लॉट नंबर सांगा, उदा: 'लॉट {flagged[0]} हो 2200'.",
            )
        return None, _say(
            bucket, "No flagged lot or value found to confirm.",
            "Confirm karne ke liye koi flagged lot ya value nahi mili.",
            "உறுதிப்படுத்த வேண்டிய எச்சரிக்கை லாட் இல்லை.",
            "निश्चित करण्यासाठी कोणताही प्रलंबित लॉट नाही.",
        )

    lot = lots_map.get(int(target))
    if not lot or lot["state"] == FINALIZED or not lot.get("anomaly_flags"):
        return int(target), _say(
            bucket, f"Lot {target} has nothing waiting for confirmation.",
            f"Lot {target} mein confirm karne ke liye kuch nahi hai.",
            f"லாட் {target} இல் உறுதிப்படுத்த எதுவும் இல்லை.",
            f"लॉट {target} मध्ये निश्चित करण्यासारखे काही नाही.",
        )

    anomalies = lot["anomaly_flags"]
    value = slots.get("confirmed_value")
    if value not in (None, ""):
        numeric = next((a for a in anomalies if a.get("field") in ("rate_per_qtl", "net_weight_qtl")), None)
        if numeric is None:
            return lot["lot_id"], _say(
                bucket, f"Lot {target} needs the buyer's name, not a number.",
                f"Lot {target} ke liye kharidar ka naam boliye.",
                f"லாட் {target} க்கு வாங்குபவர் பெயரைச் சொல்லுங்கள்.",
                f"लॉट {target} साठी खरेदीदाराचे नाव सांगा.",
            )
        val = float(value)
        if numeric["field"] == "rate_per_qtl":
            suggested = numeric.get("suggested_value")
            explicit = val == float(lot.get("rate_per_qtl") or 0) or (
                suggested not in (None, "") and val == float(suggested)
            )
            remaining = _without(anomalies, "rate_per_qtl")
            if not explicit:
                # A new number is itself voice input: it goes through the same band check.
                recheck = rate_anomaly(val, lot.get("crop_name", ""), registry)
                if recheck:
                    remaining.append(recheck)
            _write_lot(cur, mandi_id, lot, {"rate_per_qtl": _parse_positive(val, "Rate")}, remaining, settings, confidence=1.0)
        else:
            _apply_override(cur, mandi_id, lot, "net_weight_qtl", val, settings)
    else:
        buyer = next((a for a in anomalies if a.get("field") == "buyer_name" and a.get("suggested_value")), None)
        if buyer is None:
            return lot["lot_id"], _say(
                bucket, f"Say the value to confirm for lot {target}, for example 'yes 2200'.",
                f"Lot {target} ke liye value ke saath confirm karein, jaise 'haan 2200'.",
                f"லாட் {target} க்கு மதிப்புடன் உறுதி செய்யவும், உதா: 'ஆமாம் 2200'.",
                f"लॉट {target} साठी मूल्यासह निश्चित करा, उदा: 'हो 2200'.",
            )
        _apply_override(cur, mandi_id, lot, "buyer_name", buyer["suggested_value"], settings)

    return lot["lot_id"], _say(
        bucket, f"Lot {target} updated and confirmed.",
        f"Lot {target} update aur confirm ho gaya.",
        f"லாட் {target} புதுப்பிக்கப்பட்டு உறுதி செய்யப்பட்டது.",
        f"लॉट {target} अपडेट आणि निश्चित केला आहे.",
    )


def _persist_voice_result(
    mandi_id: str,
    result: Dict[str, Any],
    lang: str,
    lots_map: Dict[int, Dict[str, Any]],
    settings: Dict[str, Any],
    registry: Dict[str, List[Dict[str, Any]]],
) -> Dict[str, Any]:
    bucket = _lang_bucket(lang, result["raw_transcript"])
    raw_lot_id = result["slots"].get("lot_id")
    lot_id: Optional[int] = int(raw_lot_id) if raw_lot_id is not None else None
    stage = result["stage"]
    message = ""

    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute(
            """INSERT INTO voice_events (mandi_id, lot_id, stage, raw_transcript, normalized_transcript,
               extracted_slots_json, anomaly_flags_json, provider, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                mandi_id, lot_id, stage, result["raw_transcript"], result["normalized_transcript"],
                json.dumps(result["slots"], ensure_ascii=False), json.dumps(result["anomalies"], ensure_ascii=False),
                result.get("provider", "local"), datetime.now().isoformat(),
            ),
        )
        if stage == "CONFIRM":
            lot_id, message = _voice_confirm(cur, mandi_id, result, lots_map, settings, registry, bucket)
        elif stage in ("BOLI", "TULAI"):
            lot_id, message = _voice_write(cur, mandi_id, result, lots_map, settings, registry, bucket)
        conn.commit()

    if stage == "UNCLEAR":
        if result["slots"].get("reason") == "lot_not_found":
            message = _say(
                bucket,
                f"Lot {lot_id} is not in today's ledger. Check the lot number, or say the farmer and crop to open a new lot.",
                f"Lot {lot_id} aaj ke register mein nahi hai. Lot number check karein, ya naye lot ke liye kisan aur fasal boliye.",
                f"லாட் {lot_id} இன்றைய பதிவில் இல்லை. லாட் எண்ணை சரிபார்க்கவும், அல்லது புதிய லாட்டுக்கு விவசாயி, பயிர் சொல்லவும்.",
                f"लॉट {lot_id} आजच्या नोंदीत नाही. लॉट नंबर तपासा, किंवा नवीन लॉटसाठी शेतकरी आणि पीक सांगा.",
            )
            lot_id = None
        else:
            message = _say(
                bucket,
                "Lot number and rate were unclear. Example: Lot 14, Wheat, 2240 rupees, Gupta Traders.",
                "Lot number aur bhaav saaf nahi aaya. Jaise: Lot 14, gehu, 2240 rupaye, Gupta Traders.",
                "லாட் எண் மற்றும் விவரம் தெளிவாக இல்லை. உதாரணம்: லாட் 14, கோதுமை, 2240 ரூபாய், குப்தா டிரேடர்ஸ்.",
                "लॉट नंबर आणि दर स्पष्ट समजला नाही. उदा: लॉट 14, गहू, 2240 रुपये, गुप्ता ट्रेडर्स.",
            )
    elif stage == "QUERY":
        target_lot = lots_map.get(lot_id) if lot_id is not None else None
        if target_lot:
            net_pay = (target_lot.get("settlement") or {}).get("net_farmer_payable", 0)
            rate = target_lot["rate_per_qtl"]
            wt = target_lot["net_weight_qtl"]
            crop = target_lot["crop_name"]
            st = target_lot["state"]
            message = _say(
                bucket,
                f"Lot {lot_id} ({crop}) is {st}. Rate ₹{rate:,.2f}, weight {wt} Qtl, net payable ₹{net_pay:,.2f}.",
                f"Lot {lot_id} ({crop}) status: {st}. Rate ₹{rate:,.2f}, wazan {wt} Qtl, kisan patti ₹{net_pay:,.2f}.",
                f"லாட் {lot_id} ({crop}) நிலை: {st}. விலை ₹{rate:,.2f}, எடை {wt} குவிண்டால், விவசாயி தொகை ₹{net_pay:,.2f}.",
                f"लॉट {lot_id} ({crop}) स्थिती: {st}. दर ₹{rate:,.2f}, वजन {wt} क्विंटल, शेतकरी रक्कम ₹{net_pay:,.2f}.",
            )
        else:
            total_val = sum(((l.get("settlement") or {}).get("net_farmer_payable") or 0) for l in lots_map.values())
            n = len(lots_map)
            message = _say(
                bucket,
                f"There are {n} lots. Total settled value is ₹{total_val:,.2f}.",
                f"Kul {n} lots hain. Settled value ₹{total_val:,.2f} hai.",
                f"மொத்தம் {n} லாட்கள் உள்ளன. தீர்வு மதிப்பு ₹{total_val:,.2f}.",
                f"एकूण {n} लॉट आहेत. एकूण रक्कम ₹{total_val:,.2f}.",
            )

    updated_lot = fetch_lot(lot_id, mandi_id) if lot_id is not None else None
    if not message and updated_lot:
        if updated_lot["state"] == "TULAI_RECONCILED":
            net_pay = updated_lot["settlement"].get("net_farmer_payable", 0)
            message = _say(
                bucket,
                f"Lot {lot_id} weighed. Net farmer payable ₹{net_pay:,.2f}.",
                f"Lot {lot_id} tulai complete. Kisan patti ₹{net_pay:,.2f} taiyar hai.",
                f"லாட் {lot_id} எடை முடிந்தது. விவசாயி பட்டி ₹{net_pay:,.2f} தயார்.",
                f"लॉट {lot_id} तोलाई पूर्ण झाली. शेतकरी पट्टी ₹{net_pay:,.2f} तयार आहे.",
            )
        elif stage == "BOLI":
            buyer = updated_lot["buyer_name"]
            rate = updated_lot["rate_per_qtl"]
            message = _say(
                bucket,
                f"Lot {lot_id}, {buyer}, ₹{rate:,.2f} saved.",
                f"Lot {lot_id}, {buyer}, ₹{rate:,.2f} save ho gaya.",
                f"லாட் {lot_id}, {buyer}, ₹{rate:,.2f} சேமிக்கப்பட்டது.",
                f"लॉट {lot_id}, {buyer}, ₹{rate:,.2f} जतन झाले.",
            )
        else:
            message = _say(
                bucket, f"Lot {lot_id} weight saved.", f"Lot {lot_id} ka wazan save ho gaya.",
                f"லாட் {lot_id} எடை சேமிக்கப்பட்டது.", f"लॉट {lot_id} चे वजन जतन झाले.",
            )

    return {"parsed": result, "lot": updated_lot, **_speech(bucket, message)}


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------
@app.get("/api/health")
def health():
    caps = ai_capabilities()
    db_ok = True
    try:
        with get_conn() as conn:
            conn.execute("SELECT 1").fetchone()
    except Exception:
        db_ok = False
    body = {
        "status": "ok" if db_ok else "degraded",
        "product": "BoliLedger v3.2",
        "db_backend": "postgres" if is_postgres() else "sqlite",
        "db_ok": db_ok,
        **caps,
    }
    return JSONResponse(status_code=200 if db_ok else 503, content=body)


@app.get("/api/workspace")
def get_workspace(request: Request, mandi_id: Optional[str] = None):
    mid = _resolve_mandi(request, mandi_id)
    caps = ai_capabilities()
    settings_full = fetch_settings(mid, include_hash=True)
    pin_hash = settings_full.pop("pin_hash", "")
    base = {"mandi_id": mid, "db_backend": "postgres" if is_postgres() else "sqlite", **caps}
    if not _is_authorized(request, mid, pin_hash):
        return {
            **base,
            "locked": True,
            "settings": {"mandi_id": mid, "display_name": settings_full["display_name"], "has_pin": True},
            "registry": {"FARMER": [], "BUYER": [], "CROP": []},
            "lots": [],
            "workspaces": _visible_workspaces(mid),
        }
    return {
        **base,
        "locked": False,
        "settings": settings_full,
        "registry": fetch_registry(mid),
        "lots": fetch_lots(mid),
        "workspaces": _visible_workspaces(mid),
    }


@app.post("/api/workspace")
def create_or_load_workspace(request: Request, payload: WorkspaceCreateInput):
    mid = _clean_mandi_id(payload.mandi_id)
    exists = workspace_exists(mid)
    token = ""
    if not exists:
        pin = (payload.pin or "").strip()
        if pin:
            pin = _validate_new_pin(pin)
        elif is_production() and mid != DEFAULT_MANDI_ID:
            raise HTTPException(status_code=400, detail="A PIN is required to create a workspace.")
        with get_conn() as conn:
            cur = conn.cursor()
            ensure_workspace(cur, mid, display_name=(payload.display_name or payload.mandi_id).strip())
            if pin:
                ph = hash_pin(pin)
                cur.execute("UPDATE mandi_settings SET pin_hash = ? WHERE mandi_id = ?", (ph, mid))
                token = make_workspace_token(mid, ph)
            if payload.load_sample:
                seed_registry(cur, mid)
                seed_lots(cur, mid)
            conn.commit()
    settings_full = fetch_settings(mid, include_hash=True)
    pin_hash = settings_full.pop("pin_hash", "") or ""
    locked = bool(pin_hash) and not token and not _is_authorized(request, mid, pin_hash)
    return {
        "mandi_id": mid,
        "created": not exists,
        "token": token,
        "locked": locked,
        "settings": settings_full if not locked else {"mandi_id": mid, "display_name": settings_full["display_name"], "has_pin": True},
        "registry": {"FARMER": [], "BUYER": [], "CROP": []} if locked else fetch_registry(mid),
        "lots": [] if locked else fetch_lots(mid),
        "workspaces": _visible_workspaces(mid),
    }


@app.post("/api/workspace/unlock")
def unlock_workspace(request: Request, payload: WorkspaceUnlockInput):
    mid = _clean_mandi_id(payload.mandi_id)
    key = (_client_ip(request), mid)
    wait = unlock_throttle.retry_after(key)
    if wait:
        raise HTTPException(
            status_code=429, detail="Too many incorrect PIN attempts. Try again later.",
            headers={"Retry-After": str(wait)},
        )
    try:
        s = fetch_settings(mid, include_hash=True)
    except WorkspaceNotFound:
        unlock_throttle.fail(key)
        raise HTTPException(status_code=401, detail="Invalid Mandi PIN.") from None
    pin_hash = s.get("pin_hash") or ""
    if not verify_pin(payload.pin, pin_hash):
        unlock_throttle.fail(key)
        raise HTTPException(status_code=401, detail="Invalid Mandi PIN.")
    unlock_throttle.reset(key)
    return {"mandi_id": mid, "token": make_workspace_token(mid, pin_hash)}


@app.put("/api/workspace/settings")
def put_settings(request: Request, payload: SettingsInput, mandi_id: Optional[str] = None):
    mid = _resolve_mandi(request, mandi_id)
    _require_workspace_auth(request, mid)
    data = payload.model_dump()
    if payload.pin:
        data["pin"] = _validate_new_pin(payload.pin)
    if payload.clear_pin and is_production() and mid != DEFAULT_MANDI_ID:
        raise HTTPException(status_code=400, detail="Workspaces must keep a PIN in production.")
    updated = update_settings(mid, data)
    token = None
    if payload.clear_pin:
        token = ""
    elif payload.pin:
        s = fetch_settings(mid, include_hash=True)
        token = make_workspace_token(mid, s.get("pin_hash") or "")
    return {"settings": updated, "token": token}


@app.get("/api/registry")
def get_registry(request: Request, mandi_id: Optional[str] = None):
    mid = _resolve_mandi(request, mandi_id)
    _require_workspace_auth(request, mid)
    return fetch_registry(mid)


@app.post("/api/registry")
def post_registry_item(request: Request, payload: RegistryCreateInput, mandi_id: Optional[str] = None):
    mid = _resolve_mandi(request, mandi_id)
    _require_workspace_auth(request, mid)
    etype = payload.entity_type.upper()
    if etype not in {"FARMER", "BUYER", "CROP"}:
        raise HTTPException(status_code=400, detail="entity_type must be FARMER, BUYER, or CROP")
    name = payload.canonical_name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="canonical_name is required")
    if payload.modal_max and payload.modal_min > payload.modal_max:
        raise HTTPException(status_code=400, detail="modal_min cannot be greater than modal_max")
    if any(e["canonical_name"].lower() == name.lower() for e in fetch_registry(mid).get(etype, [])):
        raise HTTPException(status_code=409, detail=f"{etype.title()} '{name}' already exists.")
    data = payload.model_dump()
    data["entity_type"] = etype
    data["canonical_name"] = name
    item = add_registry_item(mid, data)
    return {"item": item, "registry": fetch_registry(mid)}


@app.delete("/api/registry/{item_id}")
def remove_registry_item(request: Request, item_id: int, mandi_id: Optional[str] = None):
    mid = _resolve_mandi(request, mandi_id)
    _require_workspace_auth(request, mid)
    delete_registry_item(mid, item_id)
    return {"registry": fetch_registry(mid)}


@app.get("/api/lots")
def get_lots(request: Request, mandi_id: Optional[str] = None):
    mid = _resolve_mandi(request, mandi_id)
    _require_workspace_auth(request, mid)
    return {"lots": fetch_lots(mid)}


@app.post("/api/lots")
def post_lot(request: Request, payload: LotCreateInput, mandi_id: Optional[str] = None):
    mid = _resolve_mandi(request, mandi_id)
    _require_workspace_auth(request, mid)
    if not payload.farmer_name.strip() or not payload.crop_name.strip():
        raise HTTPException(status_code=400, detail="Farmer and crop are required.")
    if payload.lot_id and fetch_lot(payload.lot_id, mid):
        raise HTTPException(status_code=409, detail=f"Lot #{payload.lot_id} already exists in this mandi.")
    try:
        lot = create_lot(mid, payload.model_dump())
    except Exception as exc:
        if payload.lot_id and fetch_lot(payload.lot_id, mid):
            raise HTTPException(status_code=409, detail=f"Lot #{payload.lot_id} already exists in this mandi.") from exc
        raise
    return {"lot": lot, "lots": fetch_lots(mid)}


@app.patch("/api/lots/{lot_id}")
def patch_lot(request: Request, lot_id: int, payload: LotUpdateInput, mandi_id: Optional[str] = None):
    mid = _resolve_mandi(request, mandi_id)
    settings = _require_workspace_auth(request, mid)
    lot = _get_open_lot(mid, lot_id)

    changes = {k: v for k, v in payload.model_dump().items() if v is not None}
    for key in ("farmer_name", "crop_name", "buyer_name"):
        if key in changes:
            changes[key] = changes[key].strip()
    merged = {**lot, **changes}

    weight = float(merged.get("net_weight_qtl") or 0)
    if weight > 0 and float(merged.get("deduction_kg") or 0) >= weight * 100:
        raise HTTPException(status_code=400, detail="Cut (kg) must be less than the net weight.")

    # A manual edit resolves the flags for the values it changes, but a changed rate is
    # checked against the band again: a typed 22400 is as wrong as a misheard one.
    anomalies = list(lot.get("anomaly_flags") or [])
    if merged.get("buyer_name"):
        anomalies = _without(anomalies, "buyer_name")
    if weight > 0 and weight != float(lot.get("net_weight_qtl") or 0):
        anomalies = _without(anomalies, "net_weight_qtl")
    new_rate = float(merged.get("rate_per_qtl") or 0)
    if new_rate != float(lot.get("rate_per_qtl") or 0) or merged.get("crop_name") != lot.get("crop_name"):
        anomalies = _without(anomalies, "rate_per_qtl")
        if new_rate > 0:
            check = rate_anomaly(new_rate, merged.get("crop_name", ""), fetch_registry(mid))
            if check:
                anomalies.append(check)

    with get_conn() as conn:
        _write_lot(conn.cursor(), mid, lot, changes, anomalies, settings, confidence=1.0)
        conn.commit()
    return {"lot": fetch_lot(lot_id, mid), "lots": fetch_lots(mid)}


@app.post("/api/lots/{lot_id}/split")
def post_split_lot(request: Request, lot_id: int, payload: SplitLotInput, mandi_id: Optional[str] = None):
    mid = _resolve_mandi(request, mandi_id)
    _require_workspace_auth(request, mid)
    try:
        res = split_lot(mid, lot_id, payload.split_bags, payload.new_lot_id)
    except ValueError as exc:
        status = 404 if "not found" in str(exc) else 409 if "already exists" in str(exc) or "finalized" in str(exc) else 400
        raise HTTPException(status_code=status, detail=str(exc)) from exc
    return {**res, "lots": fetch_lots(mid)}


@app.delete("/api/lots/{lot_id}")
def remove_lot(request: Request, lot_id: int, mandi_id: Optional[str] = None):
    mid = _resolve_mandi(request, mandi_id)
    _require_workspace_auth(request, mid)
    _get_open_lot(mid, lot_id)
    if not delete_lot(lot_id, mid):
        raise HTTPException(status_code=409, detail=f"Lot #{lot_id} is finalized and cannot be deleted.")
    return {"lots": fetch_lots(mid)}


@app.post("/api/voice/process")
def process_voice(request: Request, payload: VoiceInput):
    mid = _resolve_mandi(request, payload.mandi_id)
    settings = _require_workspace_auth(request, mid)
    registry = fetch_registry(mid)
    lots_map = {l["lot_id"]: l for l in fetch_lots(mid)}
    result = parse_text_smart(payload.transcript, payload.lang, registry, lots_map)
    return _persist_voice_result(mid, result, payload.lang, lots_map, settings, registry)


@app.post("/api/voice/audio")
def process_audio(
    request: Request,
    file: UploadFile = File(...),
    lang: str = Form("hi-IN", max_length=10),
    mandi_id: Optional[str] = Form(None, max_length=60),
):
    # Sync handler: the cloud calls below block, so they must run in the worker pool,
    # not on the event loop.
    mid = _resolve_mandi(request, mandi_id)
    settings = _require_workspace_auth(request, mid)
    content_type = (file.content_type or "").split(";")[0].strip().lower()
    if content_type and not content_type.startswith("audio/") and content_type != "application/octet-stream":
        raise HTTPException(status_code=415, detail="Upload must be an audio file.")
    limit = max_audio_bytes()
    audio_bytes = file.file.read(limit + 1)
    if not audio_bytes:
        raise HTTPException(status_code=400, detail="Empty audio upload.")
    if len(audio_bytes) > limit:
        raise HTTPException(status_code=413, detail=f"Audio is larger than {limit // (1024 * 1024)} MB.")
    registry = fetch_registry(mid)
    lots_map = {l["lot_id"]: l for l in fetch_lots(mid)}
    try:
        result = parse_audio_smart(audio_bytes, content_type or "audio/wav", lang, registry, lots_map)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return _persist_voice_result(mid, result, lang, lots_map, settings, registry)


@app.post("/api/tts")
def tts_audio(request: Request, payload: TtsInput):
    mid = _resolve_mandi(request, payload.mandi_id)
    _require_workspace_auth(request, mid)
    audio_b64 = synthesize_tts_sarvam(payload.text, payload.lang)
    return {"audio_base64": audio_b64, "mime_type": "audio/wav" if audio_b64 else None}


@app.post("/api/lots/resolve-anomaly")
def resolve_anomaly(request: Request, payload: OverrideInput):
    mid = _resolve_mandi(request, payload.mandi_id)
    settings = _require_workspace_auth(request, mid)
    lot = _get_open_lot(mid, payload.lot_id)
    with get_conn() as conn:
        _apply_override(conn.cursor(), mid, lot, payload.field, payload.value, settings)
        conn.commit()
    bucket = _lang_bucket(payload.lang)
    text = _say(
        bucket, f"Lot {payload.lot_id} updated and confirmed.",
        f"Lot {payload.lot_id} update aur confirm ho gaya.",
        f"லாட் {payload.lot_id} புதுப்பிக்கப்பட்டு உறுதி செய்யப்பட்டது.",
        f"लॉट {payload.lot_id} अपडेट आणि निश्चित केला आहे.",
    )
    return {"lot": fetch_lot(payload.lot_id, mid), **_speech(bucket, text)}


@app.post("/api/lots/{lot_id}/finalize")
def finalize_lot(request: Request, lot_id: int, lang: str = "hi-IN", mandi_id: Optional[str] = None):
    mid = _resolve_mandi(request, mandi_id)
    settings = _require_workspace_auth(request, mid)
    lot = fetch_lot(lot_id, mid)
    if not lot:
        raise HTTPException(status_code=404, detail="Lot not found")
    if lot["state"] == FINALIZED:
        raise HTTPException(status_code=409, detail=f"Lot #{lot_id} is already finalized.")
    if lot["state"] == REVIEW_FLAGGED or lot.get("anomaly_flags"):
        raise HTTPException(status_code=409, detail=f"Lot #{lot_id} has values under review. Confirm them before finalizing.")
    if lot["rate_per_qtl"] <= 0 or lot["net_weight_qtl"] <= 0 or not (lot.get("buyer_name") or "").strip():
        raise HTTPException(status_code=400, detail="Buyer, Boli rate and Tulai weight are all required before finalizing.")

    settlement = _compute_with_settings(
        lot["net_weight_qtl"], lot["deduction_kg"], lot["rate_per_qtl"], lot["bags"], settings
    )
    with get_conn() as conn:
        cur = conn.execute(
            """UPDATE lots SET state='FINALIZED', settlement_json=?, anomaly_flags_json='[]', updated_at=?
               WHERE lot_id=? AND mandi_id=? AND state NOT IN ('FINALIZED', 'REVIEW_FLAGGED')""",
            (json.dumps(settlement), datetime.now().isoformat(), lot_id, mid),
        )
        if cur.rowcount == 0:
            raise HTTPException(status_code=409, detail=f"Lot #{lot_id} changed while finalizing; reload and retry.")
        conn.commit()
    updated = fetch_lot(lot_id, mid)
    bucket = _lang_bucket(lang)
    text = _say(
        bucket, f"Lot {lot_id} finalized. Receipt and Tally XML are ready.",
        f"Lot {lot_id} finalize ho gaya. Kisan patti aur Tally export taiyar hai.",
        f"லாட் {lot_id} இறுதி செய்யப்பட்டது. விவசாயி பட்டி மற்றும் Tally ஏற்றுமதி தயார்.",
        f"लॉट {lot_id} निश्चित झाला. शेतकरी पट्टी आणि Tally निर्यात तयार आहे.",
    )
    return {"lot": updated, "whatsapp_text": build_whatsapp_patti_text(updated, lang=lang), **_speech(bucket, text)}


def _finalized_lot(mandi_id: str, lot_id: int) -> Dict[str, Any]:
    lot = fetch_lot(lot_id, mandi_id)
    if not lot:
        raise HTTPException(status_code=404, detail="Lot not found")
    if lot["state"] != FINALIZED:
        raise HTTPException(status_code=409, detail=f"Lot #{lot_id} is not finalized yet.")
    return lot


@app.get("/api/lots/{lot_id}/patti")
def get_patti(request: Request, lot_id: int, lang: str = "hi-IN", mandi_id: Optional[str] = None):
    """Read-only receipt for a finalized lot (uses the stored settlement, never recomputes)."""
    mid = _resolve_mandi(request, mandi_id)
    _require_workspace_auth(request, mid)
    lot = _finalized_lot(mid, lot_id)
    return {"lot": lot, "whatsapp_text": build_whatsapp_patti_text(lot, lang=lang)}


@app.get("/api/lots/{lot_id}/tally-xml")
def download_tally_xml(request: Request, lot_id: int, mandi_id: Optional[str] = None):
    mid = _resolve_mandi(request, mandi_id)
    _require_workspace_auth(request, mid)
    lot = _finalized_lot(mid, lot_id)
    xml_data = generate_tally_xml(lot)
    return Response(
        content=xml_data,
        media_type="application/xml",
        headers={"Content-Disposition": f"attachment; filename=BoliLedger_{mid}_Lot_{lot_id}_Tally.xml"},
    )


@app.get("/api/audit")
def get_audit_and_summary(request: Request, mandi_id: Optional[str] = None, limit: int = 50):
    mid = _resolve_mandi(request, mandi_id)
    _require_workspace_auth(request, mid)
    limit = max(1, min(int(limit), 200))
    lots = fetch_lots(mid)

    def total(*keys: str) -> float:
        cents = sum(
            round(float((l.get("settlement") or {}).get(k, 0) or 0) * 100) for l in lots for k in keys
        )
        return cents / 100

    summary = {
        "total_lots": len(lots),
        "finalized_lots": sum(1 for l in lots if l["state"] == FINALIZED),
        "gross_produce_value": total("gross_produce_value_exempt"),
        "total_apmc_rdf": total("apmc_market_fee_non_gst", "rdf_cess_non_gst"),
        "total_aadat_gst": total("aadat_commission", "gst_on_aadat_sac9986"),
        "net_farmer_payable": total("net_farmer_payable"),
    }
    return {"summary": summary, "events": fetch_voice_events(mid, limit=limit)}


@app.get("/api/report/csv")
def download_daily_csv(request: Request, mandi_id: Optional[str] = None):
    mid = _resolve_mandi(request, mandi_id)
    _require_workspace_auth(request, mid)
    lots = fetch_lots(mid)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "Lot ID", "State", "Farmer", "Crop", "Buyer", "Rate/Qtl", "Bags",
        "Net Weight Qtl", "Cut Kg", "Billable Qtl", "Gross Value", "APMC+RDF",
        "Aadat+GST", "Labor Deductions", "Net Farmer Payable", "Buyer Receivable", "Updated At",
    ])

    def money(v: Any) -> str:
        return f"{float(v or 0):.2f}"

    def safe(text: Any) -> str:
        # Neutralise spreadsheet formula injection in free-text cells.
        t = str(text or "")
        return "'" + t if t[:1] in ("=", "+", "-", "@") else t

    for l in lots:
        s = l.get("settlement") or {}
        writer.writerow([
            l["lot_id"], l["state"], safe(l["farmer_name"]), safe(l["crop_name"]), safe(l["buyer_name"]),
            money(l["rate_per_qtl"]), l["bags"], l["net_weight_qtl"], l["deduction_kg"],
            s.get("billable_weight_qtl", 0), money(s.get("gross_produce_value_exempt")),
            money(float(s.get("apmc_market_fee_non_gst", 0)) + float(s.get("rdf_cess_non_gst", 0))),
            money(float(s.get("aadat_commission", 0)) + float(s.get("gst_on_aadat_sac9986", 0))),
            money(s.get("total_farmer_deductions")), money(s.get("net_farmer_payable")),
            money(s.get("net_buyer_receivable")), l["updated_at"],
        ])
    return Response(
        content=buf.getvalue().encode("utf-8-sig"),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=BoliLedger_{mid}_Daily_Report.csv"},
    )


@app.post("/api/reset-demo")
def reset_demo(request: Request, mandi_id: Optional[str] = None):
    mid = _resolve_mandi(request, mandi_id)
    if mid != DEFAULT_MANDI_ID:
        raise HTTPException(status_code=403, detail="Reset is only available for the demo workspace.")
    _require_workspace_auth(request, mid)
    # Restore the demo completely (lots, registry, fee schedule) so a rehearsed demo can be
    # replayed with identical results.
    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute("DELETE FROM lots WHERE mandi_id = ?", (mid,))
        cur.execute("DELETE FROM voice_events WHERE mandi_id = ?", (mid,))
        cur.execute("DELETE FROM mandi_registry WHERE mandi_id = ?", (mid,))
        cur.execute(
            """UPDATE mandi_settings SET apmc_fee_pct=1.5, rdf_cess_pct=0.5, aadat_pct=2.0,
               hamali_per_bag=8.0, tulai_per_bag=4.0, apply_gst_on_aadat=1, updated_at=?
               WHERE mandi_id=?""",
            (datetime.now().isoformat(), mid),
        )
        seed_registry(cur, mid)
        seed_lots(cur, mid)
        conn.commit()
    return {"status": "reset", "lots": fetch_lots(mid), "registry": fetch_registry(mid)}


# Serve Frontend Static Files
if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


@app.get("/", response_class=HTMLResponse)
def serve_index():
    index_file = FRONTEND_DIR / "index.html"
    if not index_file.exists():
        return HTMLResponse("<h1>BoliLedger API Running</h1>")
    return HTMLResponse(index_file.read_text(encoding="utf-8"))
