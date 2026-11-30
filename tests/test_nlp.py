"""Deterministic language layer: numbers, intents, entity matching, safety gate."""
import pytest

from backend.database import seed_registry
from backend.nlp_engine import (
    detect_intent,
    normalize_indian_numbers,
    parse_utterance,
    rate_anomaly,
)


@pytest.mark.parametrize("spoken,expected", [
    ("baais sau chalis", "2240"),
    ("teis sau pachas", "2350"),          # previously parsed as 2300 (dropped "pachas")
    ("do hazar do sau chalis", "2240"),
    ("char hazar paanch sau", "4500"),
    ("ek hazar aath sau", "1800"),
    ("unnis sau nabbe", "1990"),
    ("baais hazar", "22000"),
    ("dedh hazar", "1500"),
    ("saade teen sau", "350"),
    ("saade ikkis quintal", "21.5 quintal"),
    ("byalis katte", "42 katte"),
    ("22 sau 40", "2240"),
    ("तेईस सौ पचास रुपये", "2350 रुपये"),
    ("बावीसशे चाळीस", "2240"),
    ("तेवीसशे पन्नास", "2350"),
    ("இரண்டாயிரத்து இருநூற்று நாற்பது", "2240"),
    ("இருபத்தி ஒன்னரை குவிண்டால்", "21.5 குவிண்டால்"),
    ("naalayirathu ainoothu", "4500"),
])
def test_spoken_numbers(spoken, expected):
    assert normalize_indian_numbers(spoken) == expected


@pytest.mark.parametrize("text", [
    "what do you want",        # "do" is English here
    "gupta ke saath 2200",     # "saath" = with
    "ek kisan aaya",           # "ek" = a
    "lot 14 2240 rupaye",      # plain digits are never merged
])
def test_ordinary_words_and_digits_are_left_alone(text):
    assert normalize_indian_numbers(text) == text


def test_lot_number_and_rate_stay_separate():
    assert normalize_indian_numbers("lot chaudah baais sau chalis") == "lot 14 2240"


@pytest.mark.parametrize("text,intent", [
    ("lot 15 khandelwal 2200", "BOLI"),      # contained "han"
    ("lot 14 chana 5000 gupta", "BOLI"),     # contained "han"
    ("lot 16 suresh chouhan 4500", "BOLI"),  # contained "han"
    ("haan 2200", "CONFIRM"),
    ("haan", "CONFIRM"),
    ("ஆமாம் 2200", "CONFIRM"),
    ("lot 14 weight 42 bags 21 quintal", "TULAI"),
    ("what is lot 14 status", "QUERY"),
    ("hello how are you", "UNCLEAR"),
])
def test_intent_uses_whole_words(text, intent):
    assert detect_intent(normalize_indian_numbers(text)) == intent


@pytest.fixture(scope="module")
def registry():
    """Seed registry rows, shaped like database.fetch_registry() output."""
    rows = []

    class Cur:
        def execute(self, sql, params):
            cols = [c.strip() for c in sql.split("(", 1)[1].split(")", 1)[0].split(",")]
            rows.append(dict(zip(cols, params)))
            return self

    seed_registry(Cur(), "t")
    import json
    out = {"FARMER": [], "BUYER": [], "CROP": []}
    for r in rows:
        r["aliases"] = json.loads(r["aliases_json"])
        r.setdefault("modal_min", 0.0)
        r.setdefault("modal_max", 0.0)
        out[r["entity_type"]].append(r)
    return out


def test_rate_gate_in_band_out_of_band_and_unknown_crop(registry):
    assert rate_anomaly(2240, "Wheat (Gehu)", registry) is None
    a = rate_anomaly(22000, "Onion (Pyaz)", registry)
    assert a["field"] == "rate_per_qtl" and a["suggested_value"] == 2200.0
    # Out of band but not a decimal slip: no invented midpoint suggestion.
    assert rate_anomaly(3500, "Wheat (Gehu)", registry)["suggested_value"] == ""
    # Crop not in registry: rate cannot be checked, so it must be confirmed.
    unknown = rate_anomaly(22000, "Unspecified", registry)
    assert unknown is not None and unknown["suggested_value"] == 22000
    assert rate_anomaly(0, "Wheat (Gehu)", registry)["reason"].startswith("Auction rate not detected")


def _lots():
    return {
        14: {"lot_id": 14, "farmer_name": "Ramesh Patidar", "crop_name": "Wheat (Gehu)", "state": "REVIEW_FLAGGED"},
        15: {"lot_id": 15, "farmer_name": "Ganesh Jadhav", "crop_name": "Onion (Pyaz)", "state": "REVIEW_FLAGGED"},
        16: {"lot_id": 16, "farmer_name": "Suresh Chouhan", "crop_name": "Soybean", "state": "GATE_ENTRY"},
    }


def test_confirm_with_several_flagged_lots_targets_nothing(registry):
    r = parse_utterance("haan 2200", registry, _lots())
    assert r["stage"] == "CONFIRM"
    assert r["slots"]["lot_id"] is None
    assert r["slots"]["flagged_lots"] == [14, 15]


def test_confirm_with_lot_number_targets_that_lot(registry):
    r = parse_utterance("lot 15 haan 2200", registry, _lots())
    assert r["slots"]["lot_id"] == 15 and r["slots"]["confirmed_value"] == 2200.0


def test_unknown_lot_number_is_refused_not_created(registry):
    r = parse_utterance("Lot 41 22000 rupaye Gupta Traders", registry, _lots())
    assert r["stage"] == "UNCLEAR" and r["slots"]["reason"] == "lot_not_found"


def test_new_lot_requires_registered_farmer_and_crop(registry):
    r = parse_utterance("Lot 41 Mahesh Verma gehu 2300 rupaye Gupta Traders", registry, _lots())
    assert r["stage"] == "BOLI" and r["slots"]["lot_id"] == 41 and not r["requires_review"]


def test_tulai_cut_larger_than_weight_is_flagged(registry):
    r = parse_utterance("lot 16 weight 1 quintal, 150 kilo cut", registry, _lots())
    assert r["stage"] == "TULAI" and r["requires_review"]
