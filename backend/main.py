import csv
import io
import json
import os
import re
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .ai_voice import ai_capabilities, parse_audio_smart, parse_text_smart, synthesize_tts_sarvam
from .database import (
    DEFAULT_MANDI_ID,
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
)
from .settlement import build_whatsapp_patti_text, compute_settlement, generate_tally_xml


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(title="BoliLedger API", version="3.1.0", lifespan=lifespan)

cors_raw = os.getenv("CORS_ORIGINS", "*").strip()
allow_origins = [o.strip() for o in cors_raw.split(",") if o.strip()] or ["*"]
app.add_middleware(
    CORSMiddleware,
    allow_origins=allow_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)

FRONTEND_DIR = Path(__file__).parent.parent / "frontend"


class VoiceInput(BaseModel):
    transcript: str
    lang: str = "hi-IN"
    mandi_id: Optional[str] = None


class OverrideInput(BaseModel):
    lot_id: int
    field: str
    value: str
    lang: str = "hi-IN"
    mandi_id: Optional[str] = None


class WorkspaceCreateInput(BaseModel):
    mandi_id: str
    display_name: Optional[str] = None
    load_sample: bool = True   # always seed sample lots & registry for new workspaces
    pin: Optional[str] = None


class WorkspaceUnlockInput(BaseModel):
    mandi_id: str
    pin: str


class SettingsInput(BaseModel):
    display_name: str
    apmc_fee_pct: float = 1.5
    rdf_cess_pct: float = 0.5
    aadat_pct: float = 2.0
    hamali_per_bag: float = 8.0
    tulai_per_bag: float = 4.0
    apply_gst_on_aadat: bool = True
    pin: Optional[str] = None
    clear_pin: bool = False


class RegistryCreateInput(BaseModel):
    entity_type: str  # FARMER | BUYER | CROP
    canonical_name: str
    hindi_name: str = ""
    tamil_name: str = ""
    aliases: List[str] = []
    phone: str = ""
    modal_min: float = 0.0
    modal_max: float = 0.0


class LotCreateInput(BaseModel):
    lot_id: Optional[int] = None
    farmer_name: str
    farmer_phone: str = ""
    crop_name: str
    bags: int = 0


class LotUpdateInput(BaseModel):
    farmer_name: Optional[str] = None
    crop_name: Optional[str] = None
    buyer_name: Optional[str] = None
    rate_per_qtl: Optional[float] = None
    bags: Optional[int] = None
    net_weight_qtl: Optional[float] = None
    deduction_kg: Optional[float] = None


class SplitLotInput(BaseModel):
    split_bags: int
    new_lot_id: Optional[int] = None


class TtsInput(BaseModel):
    text: str
    lang: str = "hi-IN"


def _clean_mandi_id(raw: Optional[str]) -> str:
    if not raw or not raw.strip():
        return DEFAULT_MANDI_ID
    cleaned = re.sub(r"[^a-zA-Z0-9_-]", "-", raw.strip().lower()).strip("-")
    return cleaned or DEFAULT_MANDI_ID


def _resolve_mandi(request: Request, explicit: Optional[str] = None) -> str:
    return _clean_mandi_id(
        explicit or request.query_params.get("mandi_id") or request.headers.get("X-Mandi-Id")
    )


def _extract_token(request: Request) -> str:
    return (request.headers.get("X-Mandi-Token") or request.query_params.get("token") or "").strip()


def _require_workspace_auth(request: Request, mandi_id: str) -> None:
    s = fetch_settings(mandi_id, include_hash=True)
    pin_hash = s.get("pin_hash") or ""
    if pin_hash and not verify_workspace_token(mandi_id, _extract_token(request), pin_hash):
        raise HTTPException(status_code=401, detail="Workspace PIN required or invalid.")


def _lang_bucket(lang: str, text: str = "") -> str:
    if lang.startswith("ta") or any("\u0B80" <= ch <= "\u0BFF" for ch in text):
        return "ta"
    if lang.startswith("mr"):
        return "mr"
    if lang.startswith("en"):
        return "en"
    return "hi"


def _tts_code(bucket: str) -> str:
    return {"ta": "ta-IN", "mr": "mr-IN", "en": "en-IN"}.get(bucket, "hi-IN")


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


def _apply_anomaly_override(mandi_id: str, lot_id: int, field: str, value: str, lang: str) -> Dict[str, Any]:
    lot = fetch_lot(lot_id, mandi_id)
    if not lot:
        raise HTTPException(status_code=404, detail="Lot not found")

    settings = fetch_settings(mandi_id)
    conn = get_conn()
    cur = conn.cursor()
    now = datetime.now().isoformat()

    remaining_anomalies = [a for a in (lot.get("anomaly_flags") or []) if a.get("field") != field]
    anom_json = json.dumps(remaining_anomalies)

    if field == "rate_per_qtl":
        rate = float(value)
        new_state = "REVIEW_FLAGGED" if remaining_anomalies else ("TULAI_RECONCILED" if lot["net_weight_qtl"] > 0 else "AUCTION_LOCKED")
        settlement = (
            _compute_with_settings(lot["net_weight_qtl"], lot["deduction_kg"], rate, lot["bags"], settings)
            if lot["net_weight_qtl"] > 0
            else {}
        )
        cur.execute(
            """UPDATE lots SET rate_per_qtl=?, state=?, anomaly_flags_json=?,
               confidence_score=1.0, settlement_json=?, updated_at=? WHERE lot_id=? AND mandi_id=?""",
            (rate, new_state, anom_json, json.dumps(settlement), now, lot_id, mandi_id),
        )
    elif field == "buyer_name":
        new_state = "REVIEW_FLAGGED" if remaining_anomalies else ("TULAI_RECONCILED" if lot["net_weight_qtl"] > 0 else "AUCTION_LOCKED")
        cur.execute(
            """UPDATE lots SET buyer_name=?, state=?, anomaly_flags_json=?,
               confidence_score=1.0, updated_at=? WHERE lot_id=? AND mandi_id=?""",
            (value, new_state, anom_json, now, lot_id, mandi_id),
        )
    elif field == "net_weight_qtl":
        wt = float(value)
        new_state = "REVIEW_FLAGGED" if remaining_anomalies else "TULAI_RECONCILED"
        settlement = _compute_with_settings(wt, lot["deduction_kg"], lot["rate_per_qtl"], lot["bags"], settings)
        cur.execute(
            """UPDATE lots SET net_weight_qtl=?, state=?, anomaly_flags_json=?,
               confidence_score=1.0, settlement_json=?, updated_at=? WHERE lot_id=? AND mandi_id=?""",
            (wt, new_state, anom_json, json.dumps(settlement), now, lot_id, mandi_id),
        )

    conn.commit()
    conn.close()
    updated = fetch_lot(lot_id, mandi_id)
    bucket = _lang_bucket(lang)
    tts_map = {
        "ta": f"லாட் {lot_id} புதுப்பிக்கப்பட்டு உறுதி செய்யப்பட்டது.",
        "mr": f"लॉट {lot_id} अपडेट आणि निश्चित केला आहे.",
        "en": f"Lot {lot_id} updated and confirmed.",
        "hi": f"Lot {lot_id} update aur confirm ho gaya.",
    }
    tts = tts_map[bucket]
    return {
        "lot": updated,
        "tts_hindi": tts,
        "tts_text": tts,
        "tts_lang": _tts_code(bucket),
    }


def _persist_voice_result(
    mandi_id: str, result: Dict[str, Any], lang: str, lots_map: Dict[int, Dict[str, Any]]
) -> Dict[str, Any]:
    now = datetime.now().isoformat()
    bucket = _lang_bucket(lang, result["raw_transcript"])
    tts_lang = _tts_code(bucket)
    raw_lot_id = result["slots"].get("lot_id")
    lot_id: Optional[int] = int(raw_lot_id) if raw_lot_id is not None else None

    conn = get_conn()
    cur = conn.cursor()
    ensure_workspace(cur, mandi_id)
    cur.execute(
        """INSERT INTO voice_events (mandi_id, lot_id, stage, raw_transcript, normalized_transcript,
           extracted_slots_json, anomaly_flags_json, provider, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            mandi_id,
            lot_id,
            result["stage"],
            result["raw_transcript"],
            result["normalized_transcript"],
            json.dumps(result["slots"]),
            json.dumps(result["anomalies"]),
            result.get("provider", "local"),
            now,
        ),
    )

    if result["stage"] == "CONFIRM":
        conn.commit()
        conn.close()
        target_lot = lots_map.get(lot_id) if lot_id is not None else None
        if target_lot and target_lot.get("anomaly_flags"):
            anom = target_lot["anomaly_flags"][0]
            confirmed_val = result["slots"].get("confirmed_value")
            if confirmed_val in (None, "") and anom.get("suggested_value") not in (None, ""):
                confirmed_val = anom["suggested_value"]
            if confirmed_val not in (None, ""):
                res = _apply_anomaly_override(mandi_id, int(lot_id), anom["field"], str(confirmed_val), lang)
                return {"parsed": result, **res}

        tts_missing = {
            "ta": "உறுதிப்படுத்த வேண்டிய எச்சரிக்கை லாட் இல்லை.",
            "mr": "निश्चित करण्यासाठी कोणताही प्रलंबित लॉट नाही.",
            "en": "No flagged lot or value found to confirm.",
            "hi": "Confirm karne ke liye koi flagged lot ya value nahi mili.",
        }[bucket]
        return {
            "parsed": result,
            "lot": target_lot,
            "tts_hindi": tts_missing,
            "tts_text": tts_missing,
            "tts_lang": tts_lang,
        }

    if result["stage"] == "UNCLEAR":
        conn.commit()
        conn.close()
        tts = {
            "ta": "லாட் எண் மற்றும் விவரம் தெளிவாக இல்லை. உதாரணம்: லாட் 14, கோதுமை, 2240 ரூபாய், குப்தா டிரேடர்ஸ்.",
            "mr": "लॉट नंबर आणि दर स्पष्ट समजला नाही. उदा: लॉट 14, गहू, 2240 रुपये, गुप्ता ट्रेडर्स.",
            "en": "Lot number and rate were unclear. Example: Lot 14, Wheat, 2240 rupees, Gupta Traders.",
            "hi": "Lot number aur bhaav saaf nahi aaya. Jaise: Lot 14, gehu, 2240 rupaye, Gupta Traders.",
        }[bucket]
        return {"parsed": result, "lot": None, "tts_hindi": tts, "tts_text": tts, "tts_lang": tts_lang}

    if result["stage"] == "QUERY":
        conn.commit()
        conn.close()
        target_lot = lots_map.get(lot_id) if lot_id is not None else None
        if target_lot:
            net_pay = (target_lot.get("settlement") or {}).get("net_farmer_payable", 0)
            tts = {
                "ta": f"லாட் {lot_id} ({target_lot['crop_name']}) நிலை: {target_lot['state']}. விலை ₹{int(target_lot['rate_per_qtl'])}, எடை {target_lot['net_weight_qtl']} குவிண்டால், விவசாயி தொகை ₹{int(net_pay)}.",
                "mr": f"लॉट {lot_id} ({target_lot['crop_name']}) स्थिती: {target_lot['state']}. दर ₹{int(target_lot['rate_per_qtl'])}, वजन {target_lot['net_weight_qtl']} क्विंटल, शेतकरी रक्कम ₹{int(net_pay)}.",
                "en": f"Lot {lot_id} ({target_lot['crop_name']}) is {target_lot['state']}. Rate ₹{int(target_lot['rate_per_qtl'])}, weight {target_lot['net_weight_qtl']} Qtl, net payable ₹{int(net_pay)}.",
                "hi": f"Lot {lot_id} ({target_lot['crop_name']}) status: {target_lot['state']}. Rate ₹{int(target_lot['rate_per_qtl'])}, wazan {target_lot['net_weight_qtl']} Qtl, kisan patti ₹{int(net_pay)}.",
            }[bucket]
        else:
            total_val = sum(((l.get("settlement") or {}).get("net_farmer_payable") or 0) for l in lots_map.values())
            tts = {
                "ta": f"மொத்தம் {len(lots_map)} லாட்கள் உள்ளன. தீர்வு மதிப்பு ₹{int(total_val)}.",
                "mr": f"एकूण {len(lots_map)} लॉट आहेत. एकूण रक्कम ₹{int(total_val)}.",
                "en": f"There are {len(lots_map)} lots. Total settled value is ₹{int(total_val)}.",
                "hi": f"Kul {len(lots_map)} lots hain. Settled value ₹{int(total_val)} hai.",
            }[bucket]
        return {"parsed": result, "lot": target_lot, "tts_hindi": tts, "tts_text": tts, "tts_lang": tts_lang}

    assert lot_id is not None
    settings = fetch_settings(mandi_id)
    existing = lots_map.get(lot_id)
    if not existing:
        cur.execute(
            """INSERT INTO lots (mandi_id, lot_id, dheri_no, farmer_name, crop_name, state, updated_at)
               VALUES (?, ?, ?, ?, ?, 'GATE_ENTRY', ?)""",
            (
                mandi_id,
                lot_id,
                lot_id,
                result["slots"].get("farmer_name") or "Unknown Farmer",
                result["slots"].get("crop_name") or "Unspecified",
                now,
            ),
        )
        conn.commit()
        existing = fetch_lot(lot_id, mandi_id)

    if result["stage"] == "BOLI":
        new_state = "REVIEW_FLAGGED" if result["requires_review"] else "AUCTION_LOCKED"
        cur.execute(
            """UPDATE lots SET farmer_name=?, crop_name=?, buyer_name=?, rate_per_qtl=?,
               state=?, anomaly_flags_json=?, confidence_score=?, updated_at=?
               WHERE lot_id=? AND mandi_id=?""",
            (
                result["slots"].get("farmer_name") or existing["farmer_name"],
                result["slots"].get("crop_name") or existing["crop_name"],
                result["slots"].get("buyer_name") or existing["buyer_name"],
                result["slots"].get("rate_per_qtl", 0.0),
                new_state,
                json.dumps(result["anomalies"]),
                result["overall_confidence"],
                now,
                lot_id,
                mandi_id,
            ),
        )
    else:  # TULAI
        bags = result["slots"].get("bags") or existing["bags"]
        net_qtl = result["slots"].get("net_weight_qtl", 0.0)
        ded_kg = result["slots"].get("deduction_kg", 0.0)
        rate = existing["rate_per_qtl"]

        settlement = (
            _compute_with_settings(net_qtl, ded_kg, rate, bags, settings)
            if (net_qtl > 0 and rate > 0)
            else {}
        )
        new_state = "REVIEW_FLAGGED" if result["requires_review"] else "TULAI_RECONCILED"
        cur.execute(
            """UPDATE lots SET bags=?, net_weight_qtl=?, deduction_kg=?, state=?,
               anomaly_flags_json=?, confidence_score=?, settlement_json=?, updated_at=?
               WHERE lot_id=? AND mandi_id=?""",
            (
                bags,
                net_qtl,
                ded_kg,
                new_state,
                json.dumps(result["anomalies"]),
                result["overall_confidence"],
                json.dumps(settlement),
                now,
                lot_id,
                mandi_id,
            ),
        )

    conn.commit()
    conn.close()

    updated_lot = fetch_lot(lot_id, mandi_id)
    if result["requires_review"]:
        anom = result["anomalies"][0]
        tts = {
            "ta": anom.get("prompt_tamil", anom["prompt_hindi"]),
            "mr": anom.get("prompt_marathi", anom["prompt_hindi"]),
            "en": anom["reason"],
            "hi": anom["prompt_hindi"],
        }[bucket]
    elif result["stage"] == "BOLI":
        tts = {
            "ta": f"லாட் {lot_id}, {updated_lot['buyer_name']}, {int(updated_lot['rate_per_qtl'])} ரூபாய் சேமிக்கப்பட்டது.",
            "mr": f"लॉट {lot_id}, {updated_lot['buyer_name']}, {int(updated_lot['rate_per_qtl'])} रुपये जतन झाले.",
            "en": f"Lot {lot_id}, {updated_lot['buyer_name']}, ₹{int(updated_lot['rate_per_qtl'])} saved.",
            "hi": f"Lot {lot_id}, {updated_lot['buyer_name']}, {int(updated_lot['rate_per_qtl'])} save ho gaya.",
        }[bucket]
    else:
        net_pay = updated_lot["settlement"].get("net_farmer_payable", 0)
        tts = {
            "ta": f"லாட் {lot_id} எடை முடிந்தது. விவசாயி பட்டி {int(net_pay)} ரூபாய் தயார்.",
            "mr": f"लॉट {lot_id} तोलाई पूर्ण झाली. शेतकरी पट्टी ₹{int(net_pay)} तयार आहे.",
            "en": f"Lot {lot_id} weighment complete. Net farmer payable ₹{int(net_pay)}.",
            "hi": f"Lot {lot_id} tulai complete. Kisan patti {int(net_pay)} rupaye taiyar hai.",
        }[bucket]

    return {
        "parsed": result,
        "lot": updated_lot,
        "tts_hindi": tts,
        "tts_text": tts,
        "tts_lang": tts_lang,
    }


@app.get("/api/health")
def health():
    caps = ai_capabilities()
    return {
        "status": "ok",
        "product": "BoliLedger v3.1",
        "db_backend": "postgres" if is_postgres() else "sqlite",
        **caps,
    }


@app.get("/api/workspace")
def get_workspace(request: Request, mandi_id: Optional[str] = None):
    mid = _resolve_mandi(request, mandi_id)
    caps = ai_capabilities()
    settings_full = fetch_settings(mid, include_hash=True)
    pin_hash = settings_full.pop("pin_hash", "")
    if pin_hash and not verify_workspace_token(mid, _extract_token(request), pin_hash):
        return {
            "mandi_id": mid,
            "locked": True,
            "db_backend": "postgres" if is_postgres() else "sqlite",
            **caps,
            "settings": {"mandi_id": mid, "display_name": settings_full["display_name"], "has_pin": True},
            "registry": {"FARMER": [], "BUYER": [], "CROP": []},
            "lots": [],
            "workspaces": list_workspaces(),
        }
    return {
        "mandi_id": mid,
        "locked": False,
        "db_backend": "postgres" if is_postgres() else "sqlite",
        **caps,
        "settings": settings_full,
        "registry": fetch_registry(mid),
        "lots": fetch_lots(mid),
        "workspaces": list_workspaces(),
    }


@app.post("/api/workspace")
def create_or_load_workspace(payload: WorkspaceCreateInput):
    mid = _clean_mandi_id(payload.mandi_id)
    conn = get_conn()
    cur = conn.cursor()
    exists = cur.execute("SELECT mandi_id FROM mandi_settings WHERE mandi_id = ?", (mid,)).fetchone()
    ensure_workspace(cur, mid, display_name=(payload.display_name or payload.mandi_id).strip())
    token = ""
    if not exists and payload.pin and payload.pin.strip():
        ph = hash_pin(payload.pin.strip())
        cur.execute("UPDATE mandi_settings SET pin_hash = ? WHERE mandi_id = ?", (ph, mid))
        token = make_workspace_token(mid, ph)

    if payload.load_sample:
        reg_cnt = cur.execute("SELECT COUNT(*) AS cnt FROM mandi_registry WHERE mandi_id = ?", (mid,)).fetchone()
        if reg_cnt and reg_cnt["cnt"] == 0:
            seed_registry(cur, mid)
        lot_cnt = cur.execute("SELECT COUNT(*) AS cnt FROM lots WHERE mandi_id = ?", (mid,)).fetchone()
        if lot_cnt and lot_cnt["cnt"] == 0:
            seed_lots(cur, mid)
    conn.commit()
    conn.close()
    settings_full = fetch_settings(mid, include_hash=True)
    locked = bool(settings_full.get("pin_hash")) and not token
    settings_full.pop("pin_hash", None)
    return {
        "mandi_id": mid,
        "token": token,
        "locked": locked,
        "settings": settings_full,
        "registry": {"FARMER": [], "BUYER": [], "CROP": []} if locked else fetch_registry(mid),
        "lots": [] if locked else fetch_lots(mid),
        "workspaces": list_workspaces(),
    }


@app.post("/api/workspace/unlock")
def unlock_workspace(payload: WorkspaceUnlockInput):
    mid = _clean_mandi_id(payload.mandi_id)
    s = fetch_settings(mid, include_hash=True)
    pin_hash = s.get("pin_hash") or ""
    if not verify_pin(payload.pin, pin_hash):
        raise HTTPException(status_code=401, detail="Invalid Mandi PIN.")
    return {"mandi_id": mid, "token": make_workspace_token(mid, pin_hash)}


@app.put("/api/workspace/settings")
def put_settings(request: Request, payload: SettingsInput, mandi_id: Optional[str] = None):
    mid = _resolve_mandi(request, mandi_id)
    _require_workspace_auth(request, mid)
    updated = update_settings(mid, payload.model_dump())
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
    if payload.entity_type.upper() not in {"FARMER", "BUYER", "CROP"}:
        raise HTTPException(status_code=400, detail="entity_type must be FARMER, BUYER, or CROP")
    item = add_registry_item(mid, payload.model_dump())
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
    if payload.lot_id and fetch_lot(payload.lot_id, mid):
        raise HTTPException(status_code=409, detail=f"Lot #{payload.lot_id} already exists in this mandi.")
    lot = create_lot(mid, payload.model_dump())
    return {"lot": lot, "lots": fetch_lots(mid)}


@app.patch("/api/lots/{lot_id}")
def patch_lot(request: Request, lot_id: int, payload: LotUpdateInput, mandi_id: Optional[str] = None):
    mid = _resolve_mandi(request, mandi_id)
    _require_workspace_auth(request, mid)
    lot = fetch_lot(lot_id, mid)
    if not lot:
        raise HTTPException(status_code=404, detail="Lot not found")
    if lot["state"] == "FINALIZED":
        raise HTTPException(status_code=400, detail="Finalized lots are immutable.")

    farmer = payload.farmer_name if payload.farmer_name is not None else lot["farmer_name"]
    crop = payload.crop_name if payload.crop_name is not None else lot["crop_name"]
    buyer = payload.buyer_name if payload.buyer_name is not None else lot["buyer_name"]
    rate = float(payload.rate_per_qtl) if payload.rate_per_qtl is not None else float(lot["rate_per_qtl"])
    bags = int(payload.bags) if payload.bags is not None else int(lot["bags"])
    net_qtl = float(payload.net_weight_qtl) if payload.net_weight_qtl is not None else float(lot["net_weight_qtl"])
    ded_kg = float(payload.deduction_kg) if payload.deduction_kg is not None else float(lot["deduction_kg"])

    settings = fetch_settings(mid)
    settlement = (
        _compute_with_settings(net_qtl, ded_kg, rate, bags, settings)
        if (net_qtl > 0 and rate > 0)
        else {}
    )
    if net_qtl > 0 and rate > 0:
        new_state = "TULAI_RECONCILED"
    elif buyer and rate > 0:
        new_state = "AUCTION_LOCKED"
    else:
        new_state = "GATE_ENTRY"

    conn = get_conn()
    conn.execute(
        """UPDATE lots SET farmer_name=?, crop_name=?, buyer_name=?, rate_per_qtl=?,
           bags=?, net_weight_qtl=?, deduction_kg=?, state=?, anomaly_flags_json='[]',
           settlement_json=?, updated_at=? WHERE lot_id=? AND mandi_id=?""",
        (
            farmer,
            crop,
            buyer,
            rate,
            bags,
            net_qtl,
            ded_kg,
            new_state,
            json.dumps(settlement),
            datetime.now().isoformat(),
            lot_id,
            mid,
        ),
    )
    conn.commit()
    conn.close()
    return {"lot": fetch_lot(lot_id, mid), "lots": fetch_lots(mid)}


@app.post("/api/lots/{lot_id}/split")
def post_split_lot(request: Request, lot_id: int, payload: SplitLotInput, mandi_id: Optional[str] = None):
    mid = _resolve_mandi(request, mandi_id)
    _require_workspace_auth(request, mid)
    try:
        res = split_lot(mid, lot_id, payload.split_bags, payload.new_lot_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {**res, "lots": fetch_lots(mid)}


@app.delete("/api/lots/{lot_id}")
def remove_lot(request: Request, lot_id: int, mandi_id: Optional[str] = None):
    mid = _resolve_mandi(request, mandi_id)
    _require_workspace_auth(request, mid)
    delete_lot(lot_id, mid)
    return {"lots": fetch_lots(mid)}


@app.post("/api/voice/process")
def process_voice(request: Request, payload: VoiceInput):
    mid = _resolve_mandi(request, payload.mandi_id)
    _require_workspace_auth(request, mid)
    registry = fetch_registry(mid)
    lots_map = {l["lot_id"]: l for l in fetch_lots(mid)}
    result = parse_text_smart(payload.transcript, payload.lang, registry, lots_map)
    return _persist_voice_result(mid, result, payload.lang, lots_map)


@app.post("/api/voice/audio")
async def process_audio(
    request: Request,
    file: UploadFile = File(...),
    lang: str = Form("hi-IN"),
    mandi_id: Optional[str] = Form(None),
):
    mid = _resolve_mandi(request, mandi_id)
    _require_workspace_auth(request, mid)
    audio_bytes = await file.read()
    if not audio_bytes:
        raise HTTPException(status_code=400, detail="Empty audio upload.")
    registry = fetch_registry(mid)
    lots_map = {l["lot_id"]: l for l in fetch_lots(mid)}
    try:
        result = parse_audio_smart(
            audio_bytes, file.content_type or "audio/wav", lang, registry, lots_map
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return _persist_voice_result(mid, result, lang, lots_map)


@app.post("/api/tts")
def tts_audio(payload: TtsInput):
    audio_b64 = synthesize_tts_sarvam(payload.text, payload.lang)
    return {"audio_base64": audio_b64, "mime_type": "audio/wav" if audio_b64 else None}


@app.post("/api/lots/resolve-anomaly")
def resolve_anomaly(request: Request, payload: OverrideInput):
    mid = _resolve_mandi(request, payload.mandi_id)
    _require_workspace_auth(request, mid)
    return _apply_anomaly_override(mid, payload.lot_id, payload.field, payload.value, payload.lang)


@app.post("/api/lots/{lot_id}/finalize")
def finalize_lot(request: Request, lot_id: int, lang: str = "hi-IN", mandi_id: Optional[str] = None):
    mid = _resolve_mandi(request, mandi_id)
    _require_workspace_auth(request, mid)
    lot = fetch_lot(lot_id, mid)
    if not lot:
        raise HTTPException(status_code=404, detail="Lot not found")
    if lot["rate_per_qtl"] <= 0 or lot["net_weight_qtl"] <= 0:
        raise HTTPException(status_code=400, detail="Both Boli rate and Tulai weight are required before finalizing.")

    settings = fetch_settings(mid)
    settlement = _compute_with_settings(
        lot["net_weight_qtl"], lot["deduction_kg"], lot["rate_per_qtl"], lot["bags"], settings
    )
    conn = get_conn()
    conn.execute(
        "UPDATE lots SET state='FINALIZED', settlement_json=?, anomaly_flags_json='[]', updated_at=? WHERE lot_id=? AND mandi_id=?",
        (json.dumps(settlement), datetime.now().isoformat(), lot_id, mid),
    )
    conn.commit()
    conn.close()
    updated = fetch_lot(lot_id, mid)
    bucket = _lang_bucket(lang)
    tts = {
        "ta": f"லாட் {lot_id} இறுதி செய்யப்பட்டது. விவசாயி பட்டி மற்றும் Tally ஏற்றுமதி தயார்.",
        "mr": f"लॉट {lot_id} निश्चित झाला. शेतकरी पट्टी आणि Tally निर्यात तयार आहे.",
        "en": f"Lot {lot_id} finalized. Receipt and Tally XML are ready.",
        "hi": f"Lot {lot_id} finalize ho gaya. Kisan patti aur Tally export taiyar hai.",
    }[bucket]
    return {
        "lot": updated,
        "whatsapp_text": build_whatsapp_patti_text(updated, lang=lang),
        "tts_hindi": tts,
        "tts_text": tts,
        "tts_lang": _tts_code(bucket),
    }


@app.get("/api/lots/{lot_id}/tally-xml")
def download_tally_xml(request: Request, lot_id: int, mandi_id: Optional[str] = None):
    mid = _resolve_mandi(request, mandi_id)
    _require_workspace_auth(request, mid)
    lot = fetch_lot(lot_id, mid)
    if not lot:
        raise HTTPException(status_code=404, detail="Lot not found")
    xml_data = generate_tally_xml(lot)
    return Response(
        content=xml_data,
        media_type="application/xml",
        headers={"Content-Disposition": f"attachment; filename=BoliLedger_Lot_{lot_id}_Tally.xml"},
    )


@app.get("/api/audit")
def get_audit_and_summary(request: Request, mandi_id: Optional[str] = None, limit: int = 50):
    mid = _resolve_mandi(request, mandi_id)
    _require_workspace_auth(request, mid)
    lots = fetch_lots(mid)
    summary = {
        "total_lots": len(lots),
        "finalized_lots": sum(1 for l in lots if l["state"] == "FINALIZED"),
        "gross_produce_value": round(sum((l.get("settlement") or {}).get("gross_produce_value_exempt", 0) for l in lots), 2),
        "total_apmc_rdf": round(
            sum(
                (l.get("settlement") or {}).get("apmc_market_fee_non_gst", 0)
                + (l.get("settlement") or {}).get("rdf_cess_non_gst", 0)
                for l in lots
            ),
            2,
        ),
        "total_aadat_gst": round(
            sum(
                (l.get("settlement") or {}).get("aadat_commission", 0)
                + (l.get("settlement") or {}).get("gst_on_aadat_sac9986", 0)
                for l in lots
            ),
            2,
        ),
        "net_farmer_payable": round(sum((l.get("settlement") or {}).get("net_farmer_payable", 0) for l in lots), 2),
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
    for l in lots:
        s = l.get("settlement") or {}
        writer.writerow([
            l["lot_id"], l["state"], l["farmer_name"], l["crop_name"], l["buyer_name"],
            l["rate_per_qtl"], l["bags"], l["net_weight_qtl"], l["deduction_kg"],
            s.get("billable_weight_qtl", 0), s.get("gross_produce_value_exempt", 0),
            round(s.get("apmc_market_fee_non_gst", 0) + s.get("rdf_cess_non_gst", 0), 2),
            round(s.get("aadat_commission", 0) + s.get("gst_on_aadat_sac9986", 0), 2),
            s.get("total_farmer_deductions", 0), s.get("net_farmer_payable", 0),
            s.get("net_buyer_receivable", 0), l["updated_at"],
        ])
    return Response(
        content=buf.getvalue().encode("utf-8-sig"),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=BoliLedger_{mid}_Daily_Report.csv"},
    )


@app.post("/api/reset-demo")
def reset_demo(request: Request, mandi_id: Optional[str] = None):
    mid = _resolve_mandi(request, mandi_id)
    _require_workspace_auth(request, mid)
    conn = get_conn()
    cur = conn.cursor()
    ensure_workspace(cur, mid)
    cur.execute("DELETE FROM lots WHERE mandi_id = ?", (mid,))
    cur.execute("DELETE FROM voice_events WHERE mandi_id = ?", (mid,))
    reg_cnt = cur.execute("SELECT COUNT(*) AS cnt FROM mandi_registry WHERE mandi_id = ?", (mid,)).fetchone()
    if not reg_cnt or reg_cnt["cnt"] == 0:
        seed_registry(cur, mid)
    seed_lots(cur, mid)
    conn.commit()
    conn.close()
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
