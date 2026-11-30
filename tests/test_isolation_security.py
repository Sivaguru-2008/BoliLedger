"""Multi-mandi isolation, workspace authentication and production configuration."""
import uuid

import pytest

from backend import config
from backend.database import list_workspaces


def new_ws(client, pin="2468", sample=True):
    mid = f"t-{uuid.uuid4().hex[:8]}"
    r = client.post("/api/workspace", json={"mandi_id": mid, "display_name": mid, "pin": pin, "load_sample": sample})
    assert r.status_code == 200, r.text
    return mid, {"X-Mandi-Token": r.json()["token"]} if pin else {}


# --- isolation -------------------------------------------------------------------------
def test_same_lot_number_in_two_mandis_is_independent(client):
    a, ha = new_ws(client)
    b, hb = new_ws(client)
    r = client.patch(f"/api/lots/14?mandi_id={a}", json={"buyer_name": "Gupta Traders", "rate_per_qtl": 2300}, headers=ha)
    assert r.status_code == 200
    lot_b = next(l for l in client.get(f"/api/lots?mandi_id={b}", headers=hb).json()["lots"] if l["lot_id"] == 14)
    assert lot_b["rate_per_qtl"] == 0 and lot_b["buyer_name"] == ""


@pytest.mark.parametrize("call", [
    lambda c, m, h: c.get(f"/api/lots?mandi_id={m}", headers=h),
    lambda c, m, h: c.get(f"/api/registry?mandi_id={m}", headers=h),
    lambda c, m, h: c.get(f"/api/audit?mandi_id={m}", headers=h),
    lambda c, m, h: c.get(f"/api/report/csv?mandi_id={m}", headers=h),
    lambda c, m, h: c.patch(f"/api/lots/14?mandi_id={m}", json={"bags": 1}, headers=h),
    lambda c, m, h: c.delete(f"/api/lots/16?mandi_id={m}", headers=h),
    lambda c, m, h: c.post(f"/api/lots/14/finalize?mandi_id={m}", headers=h),
    lambda c, m, h: c.post("/api/voice/process", json={"transcript": "Lot 14 status", "mandi_id": m}, headers=h),
    lambda c, m, h: c.post("/api/lots/resolve-anomaly", json={"lot_id": 14, "field": "buyer_name", "value": "X", "mandi_id": m}, headers=h),
    lambda c, m, h: c.put(f"/api/workspace/settings?mandi_id={m}", json={"display_name": "x", "clear_pin": True}, headers=h),
    lambda c, m, h: c.post(f"/api/registry?mandi_id={m}", json={"entity_type": "BUYER", "canonical_name": "Evil"}, headers=h),
    lambda c, m, h: c.post("/api/tts", json={"text": "hello", "mandi_id": m}, headers=h),
])
def test_token_for_one_mandi_does_not_open_another(client, call):
    a, ha = new_ws(client)
    b, _ = new_ws(client)
    assert call(client, b, ha).status_code == 401   # A's token against B
    assert call(client, b, {}).status_code == 401   # no token


def test_workspace_id_in_body_cannot_redirect_a_write(client):
    a, ha = new_ws(client)
    b, hb = new_ws(client)
    r = client.post(f"/api/voice/process?mandi_id={a}", headers=ha,
                    json={"transcript": "Lot 14, Ramesh Patidar, gehu, 2240 rupaye, Gupta Traders", "mandi_id": b})
    assert r.status_code == 401
    lot_b = next(l for l in client.get(f"/api/lots?mandi_id={b}", headers=hb).json()["lots"] if l["lot_id"] == 14)
    assert lot_b["state"] == "GATE_ENTRY"


def test_locked_workspace_reveals_no_data(client):
    a, _ = new_ws(client)
    d = client.get(f"/api/workspace?mandi_id={a}").json()
    assert d["locked"] is True and d["lots"] == [] and d["registry"]["FARMER"] == []
    assert "apmc_fee_pct" not in d["settings"]


def test_loading_someone_elses_workspace_does_not_seed_or_unlock_it(client):
    a, ha = new_ws(client, sample=False)
    r = client.post("/api/workspace", json={"mandi_id": a, "load_sample": True})
    assert r.json()["locked"] is True and r.json()["created"] is False
    assert client.get(f"/api/lots?mandi_id={a}", headers=ha).json()["lots"] == []


def test_reading_unknown_workspace_does_not_create_it(client):
    r = client.get("/api/workspace?mandi_id=probe-does-not-exist")
    assert r.status_code == 404
    assert all(w["mandi_id"] != "probe-does-not-exist" for w in list_workspaces())
    assert client.get("/api/lots?mandi_id=probe-does-not-exist").status_code == 404


def test_hostile_workspace_ids_and_names_are_stored_as_data(client):
    r = client.post("/api/workspace", json={"mandi_id": "x'; DROP TABLE lots;--", "load_sample": False, "pin": "1357"})
    assert r.status_code == 200
    mid = r.json()["mandi_id"]
    assert mid == "x---drop-table-lots"
    h = {"X-Mandi-Token": r.json()["token"]}
    name = "Robert'); DELETE FROM lots;--"
    assert client.post(f"/api/registry?mandi_id={mid}", json={"entity_type": "BUYER", "canonical_name": name}, headers=h).status_code == 200
    assert any(b["canonical_name"] == name for b in client.get(f"/api/registry?mandi_id={mid}", headers=h).json()["BUYER"])
    assert client.get("/api/lots").status_code == 200  # lots table intact


# --- authentication --------------------------------------------------------------------
def test_tokens_in_query_string_are_ignored(client):
    a, ha = new_ws(client)
    token = ha["X-Mandi-Token"]
    assert client.get(f"/api/lots?mandi_id={a}&token={token}").status_code == 401
    assert client.get(f"/api/lots?mandi_id={a}", headers=ha).status_code == 200


def test_changing_pin_invalidates_old_tokens(client):
    a, ha = new_ws(client)
    body = {"display_name": a, "pin": "9753"}
    new = client.put(f"/api/workspace/settings?mandi_id={a}", json=body, headers=ha).json()["token"]
    assert client.get(f"/api/lots?mandi_id={a}", headers=ha).status_code == 401
    assert client.get(f"/api/lots?mandi_id={a}", headers={"X-Mandi-Token": new}).status_code == 200


def test_pin_brute_force_is_throttled(client):
    a, _ = new_ws(client)
    for _ in range(10):
        assert client.post("/api/workspace/unlock", json={"mandi_id": a, "pin": "0000"}).status_code == 401
    r = client.post("/api/workspace/unlock", json={"mandi_id": a, "pin": "2468"})
    assert r.status_code == 429 and int(r.headers["Retry-After"]) > 0


@pytest.mark.parametrize("pin", ["12", "abcd", "1234567890123"])
def test_pin_format_is_enforced(client, pin):
    r = client.post("/api/workspace", json={"mandi_id": f"p-{uuid.uuid4().hex[:6]}", "pin": pin, "load_sample": False})
    assert r.status_code in (400, 422)


def test_reset_is_limited_to_the_demo_workspace(client):
    a, ha = new_ws(client)
    assert client.post(f"/api/reset-demo?mandi_id={a}", headers=ha).status_code == 403


# --- production configuration -----------------------------------------------------------
@pytest.mark.parametrize("secret,cors,problem", [
    ("", "", "APP_SECRET is not set"),
    ("change-this-to-a-long-random-string", "", "placeholder"),
    ("short-secret", "", "at least 32"),
    ("x" * 40, "*", "CORS_ORIGINS"),
])
def test_unsafe_production_config_refuses_to_start(monkeypatch, secret, cors, problem):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("APP_SECRET", secret)
    monkeypatch.setenv("CORS_ORIGINS", cors)
    with pytest.raises(RuntimeError, match=problem):
        config.validate_config()


def test_strong_production_config_starts(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("APP_SECRET", "k" * 48)
    monkeypatch.setenv("CORS_ORIGINS", "")
    config.validate_config()


def test_production_requires_pin_and_hides_other_workspaces(client, monkeypatch):
    other, _ = new_ws(client)
    monkeypatch.setenv("APP_ENV", "production")
    r = client.post("/api/workspace", json={"mandi_id": f"open-{uuid.uuid4().hex[:6]}", "load_sample": False})
    assert r.status_code == 400
    listed = [w["mandi_id"] for w in client.get("/api/workspace").json()["workspaces"]]
    assert other not in listed


# --- transport / upload hardening ---------------------------------------------------------
def test_security_headers(client):
    page = client.get("/")
    assert "frame-ancestors 'none'" in page.headers["Content-Security-Policy"]
    api = client.get("/api/health")
    assert api.headers["X-Content-Type-Options"] == "nosniff"
    assert api.json()["db_ok"] is True


def test_no_cors_headers_by_default(client):
    r = client.get("/api/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in {k.lower() for k in r.headers}


def test_audio_upload_limits(client, monkeypatch):
    up = lambda data, ctype: client.post("/api/voice/audio", data={"lang": "hi-IN"}, files={"file": ("a", data, ctype)})
    assert up(b"", "audio/wav").status_code == 400
    assert up(b"<html>", "text/html").status_code == 415
    monkeypatch.setenv("MAX_AUDIO_BYTES", "100")
    assert up(b"0" * 101, "audio/wav").status_code == 413
    monkeypatch.delenv("MAX_AUDIO_BYTES")
    # No cloud speech provider configured in tests: explicit 503, nothing written.
    before = client.get("/api/audit").json()["events"][:1]
    assert up(b"RIFF....WAVEfmt ", "audio/wav").status_code == 503
    assert client.get("/api/audit").json()["events"][:1] == before


def test_csv_neutralises_formula_injection(demo):
    demo.post("/api/lots", json={"lot_id": 77, "farmer_name": "=HYPERLINK(\"http://x\")", "crop_name": "Soybean", "bags": 1})
    csv_text = demo.get("/api/report/csv").text
    assert "'=HYPERLINK" in csv_text
