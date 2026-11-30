"""Original end-to-end suite (kept; isolation now comes from tests/conftest.py)."""
from fastapi.testclient import TestClient

from backend.main import app
from backend.nlp_engine import normalize_indian_numbers
from backend.settlement import compute_settlement

client = TestClient(app)


def test_indian_number_normalization():
    assert "2240" in normalize_indian_numbers("Lot 14 gehu baais sau chalis rupaye")
    assert "22000" in normalize_indian_numbers("pyaz baais hazar rupaye")
    assert "21.5" in normalize_indian_numbers("saade ikkis quintal")


def test_deterministic_three_bucket_settlement():
    s = compute_settlement(net_weight_qtl=21.35, deduction_kg=2.0, rate_per_qtl=2240.0, bags=42)
    assert s["billable_weight_qtl"] == 21.33
    assert s["gross_produce_value_exempt"] == round(21.33 * 2240.0, 2)
    assert s["apmc_market_fee_non_gst"] == round(s["gross_produce_value_exempt"] * 0.015, 2)
    assert s["gst_on_aadat_sac9986"] == round(s["aadat_commission"] * 0.05, 2)
    assert s["net_farmer_payable"] == round(s["gross_produce_value_exempt"] - (42 * 12), 2)


def test_end_to_end_two_stage_voice_flow_and_safety_gate():
    client.post("/api/reset-demo")

    # Stage 1: Boli with misspelled regional pronunciation ("Ramesh Patedar")
    r1 = client.post("/api/voice/process", json={
        "transcript": "Lot 14, Ramesh Patedar, gehu, baais sau chalis rupaye, Gupta Traders"
    })
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["lot"]["state"] == "AUCTION_LOCKED"
    assert d1["lot"]["farmer_name"] == "Ramesh Patidar"
    assert d1["lot"]["buyer_name"] == "Gupta Traders"
    assert d1["lot"]["rate_per_qtl"] == 2240.0

    # Safety Gate Test: Anomalous price (22,000 for Onion) MUST be flagged, never silently saved
    r_anom = client.post("/api/voice/process", json={
        "transcript": "Lot 15, Ganesh Jadhav, pyaz, baais hazar rupaye, Mahalaxmi Exports"
    })
    assert r_anom.status_code == 200
    d_anom = r_anom.json()
    assert d_anom["lot"]["state"] == "REVIEW_FLAGGED"
    assert d_anom["parsed"]["requires_review"] is True
    assert d_anom["parsed"]["anomalies"][0]["suggested_value"] == 2200.0

    # Stage 2: Tulai Reconciliation for Lot 14
    r2 = client.post("/api/voice/process", json={
        "transcript": "Lot 14 weight, 42 bags, 21 quintal 35 kilo net, 2 kilo cut"
    })
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2["lot"]["state"] == "TULAI_RECONCILED"
    assert d2["lot"]["net_weight_qtl"] == 21.35
    assert d2["lot"]["settlement"]["net_farmer_payable"] > 47000

    # Finalize & Tally XML Export
    r_fin = client.post("/api/lots/14/finalize")
    assert r_fin.status_code == 200
    assert r_fin.json()["lot"]["state"] == "FINALIZED"

    r_xml = client.get("/api/lots/14/tally-xml")
    assert r_xml.status_code == 200
    assert "<TALLYMESSAGE" in r_xml.text
    assert "Gupta Traders" in r_xml.text


def test_tamil_and_tanglish_number_normalization():
    assert "2240" in normalize_indian_numbers("லாட் 14 கோதுமை இரண்டாயிரத்து இருநூற்று நாற்பது ரூபாய்")
    assert "22000" in normalize_indian_numbers("வெங்காயம் இருபத்தி இரண்டு ஆயிரம் ரூபாய்")
    assert "21.5" in normalize_indian_numbers("இருபத்தி ஒன்னரை குவிண்டால்")
    assert "4500" in normalize_indian_numbers("Lot 16 soybean naalayirathu ainoothu roopai")
    assert "42" in normalize_indian_numbers("நாற்பத்தி இரண்டு மூட்டை")
    assert "2" in normalize_indian_numbers("இரண்டு கிலோ கழிவு")


def test_end_to_end_tamil_voice_flow_and_safety_gate():
    client.post("/api/reset-demo")

    # Stage 1: Tamil Boli
    r1 = client.post("/api/voice/process", json={
        "transcript": "லாட் 14, ரமேஷ் பாடிதார், கோதுமை, இரண்டாயிரத்து இருநூற்று நாற்பது ரூபாய், குப்தா டிரேடர்ஸ்",
        "lang": "ta-IN",
    })
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["lot"]["state"] == "AUCTION_LOCKED"
    assert d1["lot"]["farmer_name"] == "Ramesh Patidar"
    assert d1["lot"]["crop_name"] == "Wheat (Gehu)"
    assert d1["lot"]["buyer_name"] == "Gupta Traders"
    assert d1["lot"]["rate_per_qtl"] == 2240.0
    assert d1["tts_lang"] == "ta-IN"

    # Safety Gate: Tamil/Tanglish anomalous price (22,000 for Onion)
    r_anom = client.post("/api/voice/process", json={
        "transcript": "லாட் 15, கணேஷ் ஜாதவ், வெங்காயம், irupathi rendu aayiram roopai, மகாலட்சுமி எக்ஸ்போர்ட்ஸ்",
        "lang": "ta-IN",
    })
    assert r_anom.status_code == 200
    d_anom = r_anom.json()
    assert d_anom["lot"]["state"] == "REVIEW_FLAGGED"
    assert d_anom["parsed"]["requires_review"] is True
    assert d_anom["parsed"]["anomalies"][0]["suggested_value"] == 2200.0
    assert "22000" in d_anom["tts_text"]

    # Stage 2: Tamil Tulai
    r2 = client.post("/api/voice/process", json={
        "transcript": "லாட் 14 எடை, 42 மூட்டை, 21 குவிண்டால் 35 கிலோ நிகர, 2 கிலோ கழிவு",
        "lang": "ta-IN",
    })
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2["lot"]["state"] == "TULAI_RECONCILED"
    assert d2["lot"]["bags"] == 42
    assert d2["lot"]["net_weight_qtl"] == 21.35
    assert d2["lot"]["deduction_kg"] == 2.0
    assert d2["lot"]["settlement"]["net_farmer_payable"] > 47000

    # Finalize in Tamil
    r_fin = client.post("/api/lots/14/finalize?lang=ta-IN")
    assert r_fin.status_code == 200
    d_fin = r_fin.json()
    assert d_fin["lot"]["state"] == "FINALIZED"
    assert "விவசாயி பட்டி" in d_fin["whatsapp_text"]
    assert d_fin["tts_lang"] == "ta-IN"


def test_custom_workspace_dynamic_registry_and_lots():
    ws_id = "koyambedu-test"
    r_ws = client.post("/api/workspace", json={
        "mandi_id": ws_id,
        "display_name": "Koyambedu Market",
        "load_sample": False,
    })
    assert r_ws.status_code == 200
    assert r_ws.json()["mandi_id"] == ws_id

    # Update custom APMC fee settings
    r_set = client.put(f"/api/workspace/settings?mandi_id={ws_id}", json={
        "display_name": "Koyambedu Market",
        "apmc_fee_pct": 1.0,
        "rdf_cess_pct": 0.0,
        "aadat_pct": 3.0,
        "hamali_per_bag": 10.0,
        "tulai_per_bag": 5.0,
        "apply_gst_on_aadat": True,
    })
    assert r_set.status_code == 200
    assert r_set.json()["settings"]["aadat_pct"] == 3.0

    # Add custom Farmer, Buyer, and Crop in Tamil
    r_f = client.post(f"/api/registry?mandi_id={ws_id}", json={
        "entity_type": "FARMER",
        "canonical_name": "Murugan",
        "tamil_name": "முருகன்",
        "aliases": ["murugan"],
        "phone": "9840011223",
    })
    assert r_f.status_code == 200

    r_b = client.post(f"/api/registry?mandi_id={ws_id}", json={
        "entity_type": "BUYER",
        "canonical_name": "Kaveri Exports",
        "tamil_name": "காவேரி எக்ஸ்போர்ட்ஸ்",
        "aliases": ["kaveri"],
    })
    assert r_b.status_code == 200

    r_c = client.post(f"/api/registry?mandi_id={ws_id}", json={
        "entity_type": "CROP",
        "canonical_name": "Tomato",
        "tamil_name": "தக்காளி",
        "aliases": ["thakkali", "tomato"],
        "modal_min": 1200,
        "modal_max": 2400,
    })
    assert r_c.status_code == 200

    # Create a dynamic Gate-Entry Lot #101
    r_lot = client.post(f"/api/lots?mandi_id={ws_id}", json={
        "lot_id": 101,
        "farmer_name": "Murugan",
        "crop_name": "Tomato",
        "bags": 20,
    })
    assert r_lot.status_code == 200
    assert r_lot.json()["lot"]["lot_id"] == 101

    # Voice Boli & Tulai on custom Lot #101
    r_boli = client.post("/api/voice/process", json={
        "mandi_id": ws_id,
        "lang": "ta-IN",
        "transcript": "லாட் 101, முருகன், தக்காளி, 1800 ரூபாய், காவேரி எக்ஸ்போர்ட்ஸ்",
    })
    assert r_boli.status_code == 200
    assert r_boli.json()["lot"]["state"] == "AUCTION_LOCKED"
    assert r_boli.json()["lot"]["buyer_name"] == "Kaveri Exports"

    r_tulai = client.post("/api/voice/process", json={
        "mandi_id": ws_id,
        "lang": "ta-IN",
        "transcript": "லாட் 101 எடை, 20 மூட்டை, 10 குவிண்டால் நிகர",
    })
    assert r_tulai.status_code == 200
    d_t = r_tulai.json()
    assert d_t["lot"]["state"] == "TULAI_RECONCILED"
    # Custom hamali(10) + tulai(5) = 15/bag * 20 bags = 300 deduction -> 18000 - 300 = 17700
    assert d_t["lot"]["settlement"]["net_farmer_payable"] == 17700.0
    assert d_t["lot"]["settlement"]["aadat_commission"] == 540.0

    # Cleanup custom lot & check health
    client.delete(f"/api/lots/101?mandi_id={ws_id}")
    r_h = client.get("/api/health")
    assert r_h.status_code == 200
    assert r_h.json()["status"] == "ok"


def test_query_unclear_missing_lot_and_manual_patch():
    client.post("/api/reset-demo")

    # Unrelated / unclear input MUST NOT modify or create any lot
    r_unclear = client.post("/api/voice/process", json={"transcript": "hello how are you"})
    assert r_unclear.status_code == 200
    assert r_unclear.json()["parsed"]["stage"] == "UNCLEAR"
    assert r_unclear.json()["lot"] is None

    # Query intent reads Lot 14 without modifying it
    r_q = client.post("/api/voice/process", json={"transcript": "What is Lot 14 status?", "lang": "en-IN"})
    assert r_q.status_code == 200
    assert r_q.json()["parsed"]["stage"] == "QUERY"
    assert r_q.json()["lot"]["lot_id"] == 14
    assert r_q.json()["lot"]["state"] == "GATE_ENTRY"

    # Missing buyer & rate should NOT hardcode fake suggestions like 2240 or Gupta Traders
    r_miss = client.post("/api/voice/process", json={"transcript": "Lot 14 gehu"})
    assert r_miss.status_code == 200
    d_miss = r_miss.json()
    assert d_miss["lot"]["state"] == "REVIEW_FLAGGED"
    suggestions = {a["field"]: a["suggested_value"] for a in d_miss["parsed"]["anomalies"]}
    assert suggestions["buyer_name"] == ""
    assert suggestions["rate_per_qtl"] == ""

    # Resolving only buyer leaves rate anomaly intact (REVIEW_FLAGGED)
    r_fix1 = client.post("/api/lots/resolve-anomaly", json={
        "lot_id": 14,
        "field": "buyer_name",
        "value": "Gupta Traders",
    })
    assert r_fix1.status_code == 200
    assert r_fix1.json()["lot"]["state"] == "REVIEW_FLAGGED"

    # Manual PATCH edit updates lot and recomputes settlement
    r_patch = client.patch("/api/lots/14", json={
        "rate_per_qtl": 2400,
        "net_weight_qtl": 20.0,
        "bags": 40,
        "deduction_kg": 0.0,
    })
    assert r_patch.status_code == 200
    d_p = r_patch.json()["lot"]
    assert d_p["state"] == "TULAI_RECONCILED"
    assert d_p["settlement"]["gross_produce_value_exempt"] == 48000.0


def test_voice_confirm_unit_conversions_and_marathi():
    client.post("/api/reset-demo")

    # 1. Per-kg rate conversion: 22 rupaye kilo -> 2200/Qtl
    r_kg = client.post("/api/voice/process", json={
        "transcript": "Lot 15, Ganesh Jadhav, pyaz, 22 rupaye kilo, Mahalaxmi Exports",
    })
    assert r_kg.status_code == 200
    assert r_kg.json()["lot"]["rate_per_qtl"] == 2200.0
    assert r_kg.json()["lot"]["state"] == "AUCTION_LOCKED"

    # 2. Gross / tare weighbridge subtraction: gross 25 quintal tare 3.5 quintal -> 21.5 Qtl
    r_gt = client.post("/api/voice/process", json={
        "transcript": "Lot 15 weight, 60 bags, gross 25 quintal tare 3.5 quintal",
    })
    assert r_gt.status_code == 200
    assert r_gt.json()["lot"]["net_weight_qtl"] == 21.5
    assert r_gt.json()["lot"]["state"] == "TULAI_RECONCILED"

    # 3. Hands-free voice CONFIRM on REVIEW_FLAGGED Lot #14
    r_anom = client.post("/api/voice/process", json={
        "transcript": "Lot 14, Ramesh Patedar, gehu, 22000 rupaye, Gupta Traders",
    })
    assert r_anom.json()["lot"]["state"] == "REVIEW_FLAGGED"

    r_conf = client.post("/api/voice/process", json={"transcript": "Haan 2200"})
    assert r_conf.status_code == 200
    assert r_conf.json()["parsed"]["stage"] == "CONFIRM"
    assert r_conf.json()["lot"]["state"] == "AUCTION_LOCKED"
    assert r_conf.json()["lot"]["rate_per_qtl"] == 2200.0

    # 4. Full Marathi Boli, Tulai, and Shetkari Patti
    assert "2240" in normalize_indian_numbers("लॉट 14 गहू बावीसशे चाळीस रुपये")
    r_mr_t = client.post("/api/voice/process", json={
        "transcript": "लॉट 14 वजन, 42 पोती, 21 क्विंटल 35 किलो",
        "lang": "mr-IN",
    })
    assert r_mr_t.status_code == 200
    assert r_mr_t.json()["lot"]["state"] == "TULAI_RECONCILED"
    assert r_mr_t.json()["tts_lang"] == "mr-IN"

    r_mr_fin = client.post("/api/lots/14/finalize?lang=mr-IN")
    assert r_mr_fin.status_code == 200
    assert "शेतकरी पट्टी" in r_mr_fin.json()["whatsapp_text"]


def test_pin_auth_split_lot_audit_csv_and_audio_upload(monkeypatch):
    from backend.database import get_conn
    ws_id = "pune-pin-test"
    conn = get_conn()
    conn.execute("DELETE FROM lots WHERE mandi_id = ?", (ws_id,))
    conn.execute("DELETE FROM mandi_registry WHERE mandi_id = ?", (ws_id,))
    conn.execute("DELETE FROM voice_events WHERE mandi_id = ?", (ws_id,))
    conn.execute("DELETE FROM mandi_settings WHERE mandi_id = ?", (ws_id,))
    conn.commit()
    conn.close()

    # Create PIN-protected workspace
    r_ws = client.post("/api/workspace", json={
        "mandi_id": ws_id,
        "display_name": "Pune Market",
        "load_sample": True,
        "pin": "4321",
    })
    assert r_ws.status_code == 200
    token = r_ws.json()["token"]
    assert token

    # Unauthenticated GET /api/lots MUST return 401
    r_unauth = client.get(f"/api/lots?mandi_id={ws_id}")
    assert r_unauth.status_code == 401

    # Unlock with wrong PIN fails; right PIN succeeds
    assert client.post("/api/workspace/unlock", json={"mandi_id": ws_id, "pin": "0000"}).status_code == 401
    r_unlock = client.post("/api/workspace/unlock", json={"mandi_id": ws_id, "pin": "4321"})
    assert r_unlock.status_code == 200
    headers = {"X-Mandi-Token": r_unlock.json()["token"]}

    # Split Lot #14 (42 bags -> 22 + 20 in Lot #17)
    r_split = client.post(
        f"/api/lots/14/split?mandi_id={ws_id}",
        json={"split_bags": 20, "new_lot_id": 17},
        headers=headers,
    )
    assert r_split.status_code == 200
    assert r_split.json()["source_lot"]["bags"] == 22
    assert r_split.json()["new_lot"]["bags"] == 20
    assert r_split.json()["new_lot"]["lot_id"] == 17

    # Audit & CSV Report
    r_aud = client.get(f"/api/audit?mandi_id={ws_id}", headers=headers)
    assert r_aud.status_code == 200
    assert r_aud.json()["summary"]["total_lots"] >= 4

    # Tokens are accepted only in the X-Mandi-Token header (never in URLs, which get logged).
    assert client.get(f"/api/report/csv?mandi_id={ws_id}&token={token}").status_code == 401
    r_csv = client.get(f"/api/report/csv?mandi_id={ws_id}", headers=headers)
    assert r_csv.status_code == 200
    assert "Net Farmer Payable" in r_csv.text

    # Mocked audio upload endpoint (/api/voice/audio)
    import backend.main as main_mod
    monkeypatch.setattr(
        main_mod,
        "parse_audio_smart",
        lambda audio_bytes, mime, lang, reg, lots: {
            "stage": "BOLI",
            "raw_transcript": "Lot 17 gehu 2300 rupaye Gupta Traders",
            "normalized_transcript": "lot 17 gehu 2300 rupaye gupta traders",
            "slots": {"lot_id": 17, "farmer_name": "Ramesh Patidar", "crop_name": "Wheat (Gehu)", "buyer_name": "Gupta Traders", "rate_per_qtl": 2300.0},
            "confidences": {"lot_id": 0.98, "farmer_name": 0.98, "crop_name": 0.98, "buyer_name": 0.98, "rate_per_qtl": 0.98},
            "overall_confidence": 0.98,
            "anomalies": [],
            "requires_review": False,
            "provider": "mock-wav",
        },
    )
    r_aud_up = client.post(
        "/api/voice/audio",
        data={"lang": "hi-IN", "mandi_id": ws_id},
        files={"file": ("test.wav", b"RIFF....WAVEfmt ", "audio/wav")},
        headers=headers,
    )
    assert r_aud_up.status_code == 200
    assert r_aud_up.json()["lot"]["lot_id"] == 17
    assert r_aud_up.json()["lot"]["state"] == "AUCTION_LOCKED"
