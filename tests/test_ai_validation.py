"""Gemini output is treated as untrusted input.

The provider is mocked (no network, no API key). Each test feeds a realistic or hostile
extraction and checks that the deterministic layer, not the model, decides what is saved.
"""
import pytest

from backend import ai_voice


@pytest.fixture()
def gemini(monkeypatch):
    """Pretend Gemini is configured and returns whatever the test puts in `reply`."""
    state = {"reply": None, "calls": 0}

    def fake_call(parts):
        state["calls"] += 1
        return state["reply"]

    monkeypatch.setattr(ai_voice, "ai_capabilities", lambda: {"gemini_enabled": True, "wispr_enabled": False, "sarvam_enabled": False})
    monkeypatch.setattr(ai_voice, "_call_gemini", fake_call)
    return state


def boli(**overrides):
    base = {"transcript": "lot 14 ...", "stage": "BOLI", "lot_id": 14, "farmer_name": "Ramesh Patidar",
            "crop_name": "Wheat (Gehu)", "buyer_name": "Gupta Traders", "rate_per_qtl": 2240,
            "confidences": {"buyer_name": 0.99, "rate_per_qtl": 0.99}}
    return {**base, **overrides}


def send(client, text="lot 14 bid"):
    r = client.post("/api/voice/process", json={"transcript": text})
    assert r.status_code == 200, r.text
    return r.json()


def test_clean_extraction_is_saved(demo, gemini):
    gemini["reply"] = boli()
    d = send(demo)
    assert d["parsed"]["provider"] == "gemini" and d["lot"]["state"] == "AUCTION_LOCKED"


def test_unregistered_buyer_is_flagged_despite_model_confidence(demo, gemini):
    gemini["reply"] = boli(buyer_name="Some New Trader", confidences={"buyer_name": 0.99})
    d = send(demo)
    assert d["lot"]["state"] == "REVIEW_FLAGGED"
    assert any(a["field"] == "buyer_name" for a in d["lot"]["anomaly_flags"])


def test_crop_alias_from_model_still_gets_the_band_check(demo, gemini):
    gemini["reply"] = boli(crop_name="wheat", rate_per_qtl=22400)
    d = send(demo)
    assert d["parsed"]["slots"]["crop_name"] == "Wheat (Gehu)"
    assert d["lot"]["state"] == "REVIEW_FLAGGED"


def test_unknown_crop_from_model_is_flagged(demo, gemini):
    gemini["reply"] = boli(crop_name="Dragon fruit", rate_per_qtl=22400)
    assert send(demo)["lot"]["state"] == "REVIEW_FLAGGED"


def test_numbers_as_strings_are_coerced(demo, gemini):
    gemini["reply"] = boli(rate_per_qtl="₹2,240", lot_id="14")
    d = send(demo)
    assert d["lot"]["rate_per_qtl"] == 2240 and d["lot"]["state"] == "AUCTION_LOCKED"


def test_invented_lot_number_is_refused(demo, gemini):
    gemini["reply"] = {"transcript": "weight 20 quintal", "stage": "TULAI", "lot_id": 99, "net_weight_qtl": 20}
    d = send(demo)
    assert d["parsed"]["stage"] == "UNCLEAR" and d["lot"] is None


@pytest.mark.parametrize("reply", [["not", "an", "object"], {"stage": "BOLI", "lot_id": {"x": 1}}, "garbage"])
def test_malformed_model_output_falls_back_to_local_parser(demo, gemini, reply):
    gemini["reply"] = reply if isinstance(reply, dict) else None
    d = send(demo, "Lot 14, Ramesh Patidar, gehu, 2240 rupaye, Gupta Traders")
    assert d["lot"]["rate_per_qtl"] == 2240
    if not isinstance(reply, dict):
        assert d["parsed"]["provider"] == "local"


def test_provider_outage_uses_local_parser(demo, gemini):
    gemini["reply"] = None
    d = send(demo, "Lot 14, Ramesh Patidar, gehu, 2240 rupaye, Gupta Traders")
    assert d["parsed"]["provider"] == "local" and d["lot"]["state"] == "AUCTION_LOCKED"


def test_model_confirm_without_lot_does_not_guess(demo, gemini):
    demo.post("/api/voice/process", json={"transcript": "Lot 14 Ramesh gehu 22400 rupaye Gupta Traders"})
    demo.post("/api/voice/process", json={"transcript": "Lot 15 Ganesh pyaz 22000 rupaye Mahalaxmi Exports"})
    gemini["reply"] = {"transcript": "haan", "stage": "CONFIRM", "lot_id": None, "confirmed_value": "2200"}
    d = send(demo, "haan")
    assert d["lot"] is None


def test_gemini_key_is_sent_in_header_not_url(monkeypatch):
    seen = {}

    class Resp:
        status_code = 200

        @staticmethod
        def json():
            return {"candidates": [{"content": {"parts": [{"text": "{\"stage\": \"UNCLEAR\"}"}]}}]}

    def fake_post(url, json=None, headers=None, timeout=None):
        seen["url"], seen["headers"] = url, headers or {}
        return Resp()

    monkeypatch.setenv("GEMINI_API_KEY", "secret-key-123")
    monkeypatch.delenv("BOLILEDGER_DISABLE_AI", raising=False)
    monkeypatch.setattr(ai_voice.httpx, "post", fake_post)
    assert ai_voice._call_gemini([{"text": "x"}]) == {"stage": "UNCLEAR"}
    assert "secret-key-123" not in seen["url"]
    assert seen["headers"]["x-goog-api-key"] == "secret-key-123"


# --- Wispr Flow speech-to-text (https://api-docs.wisprflow.ai/request_schema) ---------------
class _WisprResp:
    def __init__(self, status, body):
        self.status_code = status
        self._body = body

    def json(self):
        return self._body


def test_wispr_request_matches_documented_schema(monkeypatch, demo):
    seen = {}

    def fake_post(url, json=None, headers=None, timeout=None):
        seen.update(url=url, body=json, headers=headers)
        return _WisprResp(200, {"id": "x", "text": "Lot 14, Ramesh Patidar, gehu, 2240 rupaye, Gupta Traders",
                                "detected_language": "hi", "total_time": 400, "generated_tokens": 12})

    monkeypatch.setenv("WISPR_API_KEY", "wispr-test-key")
    monkeypatch.delenv("BOLILEDGER_DISABLE_AI", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setattr(ai_voice.httpx, "post", fake_post)

    r = demo.post("/api/voice/audio", data={"lang": "hi-IN"}, files={"file": ("a.wav", b"RIFF....WAVEfmt ", "audio/wav")})
    assert r.status_code == 200, r.text
    d = r.json()
    # Wispr transcribed; the deterministic parser extracted and validated.
    assert d["parsed"]["provider"] == "wispr+local"
    assert d["lot"]["rate_per_qtl"] == 2240 and d["lot"]["state"] == "AUCTION_LOCKED"

    assert seen["url"] == "https://platform-api.wisprflow.ai/api/v1/dash/api"
    assert seen["headers"]["Authorization"] == "Bearer wispr-test-key"
    body = seen["body"]
    assert set(body) == {"audio", "language", "context"}
    assert body["language"] == ["hi", "en"]
    ctx = body["context"]
    assert ctx["app"] == {"name": "BoliLedger", "type": "other"}
    assert set(ctx["textbox_contents"]) == {"before_text", "selected_text", "after_text"}
    assert "before_text" not in ctx  # belongs inside textbox_contents
    vocab = ctx["dictionary_context"]
    assert {"Ramesh Patidar", "Gupta Traders", "Wheat (Gehu)", "கோதுமை"} <= set(vocab)
    assert len(vocab) <= ai_voice.WISPR_MAX_DICTIONARY


def test_wispr_failure_is_reported_not_guessed(monkeypatch, demo, caplog):
    monkeypatch.setenv("WISPR_API_KEY", "wispr-test-key")
    monkeypatch.delenv("BOLILEDGER_DISABLE_AI", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setattr(ai_voice.httpx, "post", lambda *a, **k: _WisprResp(500, {"detail": "Error running inference"}))
    before = demo.get("/api/lots").json()["lots"]
    r = demo.post("/api/voice/audio", data={"lang": "ta-IN"}, files={"file": ("a.wav", b"RIFF....WAVEfmt ", "audio/wav")})
    assert r.status_code == 503
    assert demo.get("/api/lots").json()["lots"] == before
    assert "Wispr transcription returned HTTP 500" in caplog.text


def test_english_requests_force_english():
    assert ai_voice._wispr_languages("en-IN") == ["en"]
    assert ai_voice._wispr_languages("ta-IN") == ["ta", "en"]


# --- Gemini outage handling (live check on 2026-11-30 saw repeated 503s) ---------------------
@pytest.fixture()
def gemini_http(monkeypatch):
    """Real _call_gemini with a scripted HTTP layer. Each entry is a status code or 'timeout'."""
    import httpx

    ai_voice._model_cooldown.clear()
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.delenv("BOLILEDGER_DISABLE_AI", raising=False)
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    monkeypatch.delenv("GEMINI_FALLBACK_MODEL", raising=False)
    state = {"script": [], "calls": [], "now": 1000.0}
    # Simulated clock: a timeout consumes its full timeout, as it would in reality.
    monkeypatch.setattr(ai_voice.time, "monotonic", lambda: state["now"])

    class Resp:
        def __init__(self, status):
            self.status_code = status

        def json(self):
            return {"candidates": [{"content": {"parts": [{"text": '{"stage": "UNCLEAR"}'}]}}]}

    def fake_post(url, json=None, headers=None, timeout=None):
        model = url.split("/models/")[1].split(":")[0]
        state["calls"].append((model, timeout))
        outcome = state["script"].pop(0) if state["script"] else 200
        if outcome == "timeout":
            state["now"] += timeout
            raise httpx.ReadTimeout("slow")
        return Resp(outcome)

    monkeypatch.setattr(ai_voice.httpx, "post", fake_post)
    yield state
    ai_voice._model_cooldown.clear()


def test_overloaded_model_is_skipped_on_the_next_request(gemini_http):
    primary, fallback = ai_voice._gemini_models()
    gemini_http["script"] = [503, 200]
    assert ai_voice._call_gemini([{"text": "x"}]) == {"stage": "UNCLEAR"}
    assert [m for m, _ in gemini_http["calls"]] == [primary, fallback]
    gemini_http["calls"].clear()
    assert ai_voice._call_gemini([{"text": "x"}]) == {"stage": "UNCLEAR"}
    assert [m for m, _ in gemini_http["calls"]] == [fallback]  # no wasted call on the overloaded model


def test_timeouts_are_bounded_and_cooled(gemini_http):
    gemini_http["script"] = ["timeout", "timeout", "timeout"]
    assert ai_voice._call_gemini([{"text": "x"}], kind="text") is None
    per_attempt, total = ai_voice.GEMINI_BUDGET["text"]
    assert all(t <= per_attempt for _, t in gemini_http["calls"])
    assert sum(t for _, t in gemini_http["calls"]) <= total + 0.01  # 8 s + 4 s, then give up
    assert all(m in ai_voice._model_cooldown for m in ai_voice._gemini_models())


def test_auth_errors_are_not_retried(gemini_http):
    gemini_http["script"] = [401]
    assert ai_voice._call_gemini([{"text": "x"}]) is None
    assert len(gemini_http["calls"]) == 1


def test_momentary_overload_gets_one_retry(gemini_http):
    gemini_http["script"] = [503, 503, 200]  # primary, fallback, fallback retry
    assert ai_voice._call_gemini([{"text": "x"}]) == {"stage": "UNCLEAR"}
    assert len(gemini_http["calls"]) == 3


def test_text_falls_back_to_local_parser_when_gemini_is_down(gemini_http, demo):
    gemini_http["script"] = [503, 503, 503]
    r = demo.post("/api/voice/process", json={"transcript": "Lot 15, Ganesh Jadhav, pyaz, baais hazar rupaye, Mahalaxmi Exports"})
    d = r.json()
    assert d["parsed"]["provider"] == "local"
    assert d["lot"]["state"] == "REVIEW_FLAGGED"  # the safety gate still holds without the model


def test_full_outage_answers_text_instantly_from_local_parser(gemini_http, demo):
    for model in ai_voice._gemini_models():
        ai_voice._cool(model)
    d = demo.post("/api/voice/process", json={"transcript": "Lot 14, Ramesh Patidar, gehu, 2240 rupaye, Gupta Traders"}).json()
    assert gemini_http["calls"] == []  # no request to a provider known to be down
    assert d["parsed"]["provider"] == "local" and d["lot"]["state"] == "AUCTION_LOCKED"


def test_audio_still_tries_during_cooldown(gemini_http):
    for model in ai_voice._gemini_models():
        ai_voice._cool(model)
    gemini_http["script"] = [200]
    assert ai_voice._call_gemini([{"text": "x"}], kind="audio") == {"stage": "UNCLEAR"}
