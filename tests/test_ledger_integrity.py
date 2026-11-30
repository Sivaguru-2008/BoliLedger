"""Regression tests for the ledger defects found in the audit (docs/ENGINEERING_AUDIT.md).

All tests run against the demo workspace (lots 14 Wheat/Ramesh, 15 Onion/Ganesh,
16 Soybean/Suresh) reset before each test.
"""
import pytest

DEFAULT_SETTINGS = {
    "display_name": "Indore APMC (Demo)", "apmc_fee_pct": 1.5, "rdf_cess_pct": 0.5, "aadat_pct": 2.0,
    "hamali_per_bag": 8.0, "tulai_per_bag": 4.0, "apply_gst_on_aadat": True,
}


def say(client, text, lang="hi-IN"):
    r = client.post("/api/voice/process", json={"transcript": text, "lang": lang})
    assert r.status_code == 200, r.text
    return r.json()


def lot(client, lot_id):
    return next(l for l in client.get("/api/lots").json()["lots"] if l["lot_id"] == lot_id)


def ready_lot_14(client):
    say(client, "Lot 14, Ramesh Patidar, gehu, 2240 rupaye, Gupta Traders")
    d = say(client, "Lot 14 weight, 42 bags, 21 quintal 35 kilo net, 2 kilo cut")
    assert d["lot"]["state"] == "TULAI_RECONCILED"
    return d["lot"]


@pytest.fixture(autouse=True)
def _restore_settings(client):
    yield
    client.put("/api/workspace/settings", json=DEFAULT_SETTINGS)


# --- P0-1: safety gate cannot be bypassed by finalizing -------------------------------
def test_flagged_lot_cannot_be_finalized(demo):
    say(demo, "Lot 15, Ganesh Jadhav, pyaz, baais hazar rupaye, Mahalaxmi Exports")
    say(demo, "Lot 15 weight, 60 bags, 21 quintal net")
    assert lot(demo, 15)["state"] == "REVIEW_FLAGGED"
    r = demo.post("/api/lots/15/finalize")
    assert r.status_code == 409
    after = lot(demo, 15)
    assert after["state"] == "REVIEW_FLAGGED" and after["anomaly_flags"]
    assert after["settlement"] == {}  # no bill is shown for an unconfirmed rate


def test_finalize_requires_buyer_rate_and_weight(demo):
    assert demo.post("/api/lots/16/finalize").status_code == 400


# --- P0-2 / P0-3: finalized lots are immutable --------------------------------------
def test_finalize_twice_is_refused_and_receipt_never_recomputes(demo):
    ready_lot_14(demo)
    fin = demo.post("/api/lots/14/finalize")
    assert fin.status_code == 200
    stored = fin.json()["lot"]["settlement"]
    assert stored["net_buyer_receivable"] == 49738.15

    demo.put("/api/workspace/settings", json={**DEFAULT_SETTINGS, "apmc_fee_pct": 5.0})
    assert demo.post("/api/lots/14/finalize").status_code == 409

    patti = demo.get("/api/lots/14/patti?lang=en-IN")
    assert patti.status_code == 200
    assert patti.json()["lot"]["settlement"] == stored
    assert "₹47,275.20" in patti.json()["whatsapp_text"]
    assert lot(demo, 14)["settlement"] == stored


def test_finalized_lot_rejects_every_write_path(demo):
    ready_lot_14(demo)
    demo.post("/api/lots/14/finalize")
    before = lot(demo, 14)

    d = say(demo, "Lot 14, Ramesh Patidar, gehu, 2300 rupaye, Gupta Traders")
    assert "finalize" in d["tts_text"]
    d = say(demo, "Lot 14 weight, 42 bags, 25 quintal net")
    assert "finalize" in d["tts_text"]
    assert demo.patch("/api/lots/14", json={"rate_per_qtl": 2300}).status_code == 409
    assert demo.post("/api/lots/resolve-anomaly", json={"lot_id": 14, "field": "rate_per_qtl", "value": "2300"}).status_code == 409
    assert demo.post("/api/lots/14/split", json={"split_bags": 2}).status_code == 409
    assert demo.delete("/api/lots/14").status_code == 409

    assert lot(demo, 14) == before


def test_receipt_and_tally_only_for_finalized_lots(demo):
    assert demo.get("/api/lots/15/tally-xml").status_code == 409
    assert demo.get("/api/lots/15/patti").status_code == 409
    ready_lot_14(demo)
    demo.post("/api/lots/14/finalize")
    xml = demo.get("/api/lots/14/tally-xml")
    assert xml.status_code == 200 and "<AMOUNT>-49738.15</AMOUNT>" in xml.text


def test_same_figures_in_record_receipt_csv_and_tally(demo):
    ready_lot_14(demo)
    s = demo.post("/api/lots/14/finalize").json()["lot"]["settlement"]
    csv_row = next(r for r in demo.get("/api/report/csv").text.splitlines() if r.startswith("14,"))
    assert f"{s['net_farmer_payable']:.2f}" in csv_row and f"{s['net_buyer_receivable']:.2f}" in csv_row
    xml = demo.get("/api/lots/14/tally-xml").text
    assert f"<AMOUNT>{s['net_farmer_payable']:.2f}</AMOUNT>" in xml
    text = demo.get("/api/lots/14/patti").json()["whatsapp_text"]
    assert f"₹{s['net_farmer_payable']:,.2f}" in text
    summary = demo.get("/api/audit").json()["summary"]
    assert summary["net_farmer_payable"] == s["net_farmer_payable"]


# --- P0-4: settlement always follows the stored values -------------------------------
def test_rate_correction_after_weighment_recomputes_settlement(demo):
    ready_lot_14(demo)
    d = say(demo, "Lot 14, Ramesh Patidar, gehu, 2400 rupaye, Gupta Traders")
    assert d["lot"]["state"] == "TULAI_RECONCILED"
    assert d["lot"]["settlement"]["gross_produce_value_exempt"] == 51192.00  # 21.33 x 2400


def test_weighment_before_auction_then_bid(demo):
    d = say(demo, "Lot 16 weight, 35 bags, 20 quintal net")
    assert d["lot"]["state"] == "GATE_ENTRY" and d["lot"]["net_weight_qtl"] == 20.0
    d = say(demo, "Lot 16, Suresh Chouhan, soyabean, 4500 rupaye, Bansal Grains")
    assert d["lot"]["state"] == "TULAI_RECONCILED"
    assert d["lot"]["settlement"]["gross_produce_value_exempt"] == 90000.00


# --- P0-5: unknown lot / unknown crop ------------------------------------------------
def test_misheard_lot_number_creates_nothing(demo):
    d = say(demo, "Lot 41 22000 rupaye Gupta Traders")
    assert d["parsed"]["stage"] == "UNCLEAR" and d["lot"] is None
    assert all(l["lot_id"] != 41 for l in demo.get("/api/lots").json()["lots"])


def test_rate_on_crop_outside_registry_needs_confirmation(demo):
    demo.post("/api/lots", json={"lot_id": 30, "farmer_name": "Ramesh Patidar", "crop_name": "Tomato", "bags": 10})
    d = say(demo, "Lot 30 1500 rupaye Gupta Traders")
    assert d["lot"]["state"] == "REVIEW_FLAGGED"
    r = demo.post("/api/lots/resolve-anomaly", json={"lot_id": 30, "field": "rate_per_qtl", "value": "1500"})
    assert r.json()["lot"]["state"] == "AUCTION_LOCKED"


def test_farmer_that_contradicts_the_lot_is_refused(demo):
    d = say(demo, "Lot 14, Mahesh Verma, gehu, 2240 rupaye, Gupta Traders")
    assert "nothing was saved" in d["tts_text"].lower() or "kuch save nahi" in d["tts_text"].lower()
    assert lot(demo, 14)["state"] == "GATE_ENTRY" and lot(demo, 14)["rate_per_qtl"] == 0


# --- P0-6 / P0-7: voice confirmation routing ----------------------------------------
def test_numeric_confirmation_never_goes_into_buyer_name(demo):
    say(demo, "Lot 15 Ganesh pyaz 22000 rupaye")  # buyer missing + rate out of band
    d = say(demo, "haan 2200")
    assert d["lot"]["rate_per_qtl"] == 2200.0
    assert d["lot"]["buyer_name"] == ""
    assert d["lot"]["state"] == "REVIEW_FLAGGED"  # buyer still needs to be named


def test_bare_yes_with_two_flagged_lots_changes_nothing(demo):
    say(demo, "Lot 14 Ramesh gehu 22400 rupaye Gupta Traders")
    say(demo, "Lot 15 Ganesh pyaz 22000 rupaye Mahalaxmi Exports")
    d = say(demo, "haan")
    assert d["lot"] is None and "14, 15" in d["tts_text"]
    assert lot(demo, 14)["rate_per_qtl"] == 22400 and lot(demo, 15)["rate_per_qtl"] == 22000


def test_confirmation_naming_the_lot_applies_to_that_lot(demo):
    say(demo, "Lot 14 Ramesh gehu 22400 rupaye Gupta Traders")
    say(demo, "Lot 15 Ganesh pyaz 22000 rupaye Mahalaxmi Exports")
    d = say(demo, "Lot 14 haan 2240")
    assert d["lot"]["lot_id"] == 14 and d["lot"]["rate_per_qtl"] == 2240 and d["lot"]["state"] == "AUCTION_LOCKED"
    assert lot(demo, 15)["state"] == "REVIEW_FLAGGED"


def test_bare_yes_does_not_pick_one_of_two_rates(demo):
    say(demo, "Lot 15 Ganesh pyaz 22000 rupaye Mahalaxmi Exports")
    d = say(demo, "haan")
    assert d["lot"]["rate_per_qtl"] == 22000 and d["lot"]["state"] == "REVIEW_FLAGGED"


def test_new_number_in_confirmation_is_band_checked(demo):
    say(demo, "Lot 15 Ganesh pyaz 22000 rupaye Mahalaxmi Exports")
    assert say(demo, "haan 9000")["lot"]["state"] == "REVIEW_FLAGGED"
    assert say(demo, "haan 2500")["lot"]["state"] == "AUCTION_LOCKED"


def test_operator_can_explicitly_accept_the_flagged_rate(demo):
    say(demo, "Lot 15 Ganesh pyaz 22000 rupaye Mahalaxmi Exports")
    d = say(demo, "haan 22000")
    assert d["lot"]["rate_per_qtl"] == 22000 and d["lot"]["state"] == "AUCTION_LOCKED"


# --- P0-8 / P0-9 ----------------------------------------------------------------------
def test_buyer_name_containing_han_records_a_bid(demo):
    d = say(demo, "Lot 15 Khandelwal 2200")
    assert d["parsed"]["stage"] == "BOLI"
    assert d["lot"]["buyer_name"] == "Khandelwal Agro" and d["lot"]["rate_per_qtl"] == 2200


def test_hindi_number_not_in_old_table(demo):
    d = say(demo, "Lot 14 Ramesh gehu teis sau pachas rupaye Gupta Traders")
    assert d["lot"]["rate_per_qtl"] == 2350


# --- P0-10 / manual edits -----------------------------------------------------------
@pytest.mark.parametrize("body", [{"rate_per_qtl": -4000}, {"bags": -5}, {"net_weight_qtl": -1}, {"deduction_kg": -1}])
def test_negative_values_rejected(demo, body):
    assert demo.patch("/api/lots/16", json=body).status_code == 422


def test_cut_larger_than_weight_rejected(demo):
    assert demo.patch("/api/lots/16", json={"net_weight_qtl": 1, "deduction_kg": 150}).status_code == 400


def test_manual_rate_typo_is_flagged_and_can_be_confirmed(demo):
    say(demo, "Lot 14, Ramesh Patidar, gehu, 2240 rupaye, Gupta Traders")
    d = demo.patch("/api/lots/14", json={"rate_per_qtl": 22400}).json()["lot"]
    assert d["state"] == "REVIEW_FLAGGED" and d["anomaly_flags"][0]["suggested_value"] == 2240
    # Saving the edit form again without changing the rate does not clear the flag.
    d = demo.patch("/api/lots/14", json={"bags": 40}).json()["lot"]
    assert d["state"] == "REVIEW_FLAGGED"
    r = demo.post("/api/lots/resolve-anomaly", json={"lot_id": 14, "field": "rate_per_qtl", "value": "2240"})
    assert r.json()["lot"]["state"] == "AUCTION_LOCKED"


@pytest.mark.parametrize("field,value,status", [
    ("rate_per_qtl", "abc", 400), ("rate_per_qtl", "-5", 400), ("net_weight_qtl", "0", 400), ("state", "FINALIZED", 400),
])
def test_resolve_anomaly_validation(demo, field, value, status):
    assert demo.post("/api/lots/resolve-anomaly", json={"lot_id": 15, "field": field, "value": value}).status_code == status


def test_split_after_weighment_refused_and_before_allowed(demo):
    ready_lot_14(demo)
    assert demo.post("/api/lots/14/split", json={"split_bags": 10}).status_code == 400
    r = demo.post("/api/lots/15/split", json={"split_bags": 20})
    assert r.status_code == 200 and r.json()["source_lot"]["bags"] == 40
    assert demo.post("/api/lots/16/split", json={"split_bags": 5, "new_lot_id": 15}).status_code == 409


def test_missing_lot_returns_404(demo):
    assert demo.delete("/api/lots/999").status_code == 404
    assert demo.post("/api/lots/999/finalize").status_code == 404
    assert demo.patch("/api/lots/999", json={"bags": 1}).status_code == 404


def test_duplicate_lot_number_conflicts(demo):
    r = demo.post("/api/lots", json={"lot_id": 14, "farmer_name": "X", "crop_name": "Y", "bags": 1})
    assert r.status_code == 409


def test_query_reads_without_writing(demo):
    before = lot(demo, 14)
    d = say(demo, "What is Lot 14 status?", lang="en-IN")
    assert d["parsed"]["stage"] == "QUERY" and lot(demo, 14) == before


def test_every_utterance_is_recorded_in_the_audit_trail(demo):
    say(demo, "hello how are you")
    say(demo, "Lot 14, Ramesh Patidar, gehu, 2240 rupaye, Gupta Traders")
    events = demo.get("/api/audit").json()["events"]
    assert [e["stage"] for e in events[:2]] == ["BOLI", "UNCLEAR"]


def test_reset_restores_registry_and_fees_for_a_repeatable_demo(demo):
    demo.post("/api/registry", json={"entity_type": "BUYER", "canonical_name": "Leftover Buyer"})
    demo.put("/api/workspace/settings", json={**DEFAULT_SETTINGS, "apmc_fee_pct": 9.0})
    demo.post("/api/reset-demo")
    ws = demo.get("/api/workspace").json()
    assert all(b["canonical_name"] != "Leftover Buyer" for b in ws["registry"]["BUYER"])
    assert ws["settings"]["apmc_fee_pct"] == 1.5
    assert sorted(l["lot_id"] for l in ws["lots"]) == [14, 15, 16]


# --- Devanagari transcripts (what Chrome's hi-IN recognizer returns) -------------------------
def test_devanagari_boli_opens_and_locks_a_new_lot(demo):
    # A new lot is only opened when farmer and crop are matched, so this proves the Hindi-script
    # names are recognised, not just inherited from an existing lot.
    d = say(demo, "लॉट 30, महेश वर्मा, गेहूं, बाईस सौ चालीस रुपए, बंसल ग्रेन्स")
    assert d["lot"]["lot_id"] == 30
    assert (d["lot"]["farmer_name"], d["lot"]["crop_name"], d["lot"]["buyer_name"]) == ("Mahesh Verma", "Wheat (Gehu)", "Bansal Grains")
    assert d["lot"]["rate_per_qtl"] == 2240 and d["lot"]["state"] == "AUCTION_LOCKED"


def test_devanagari_weighment_reads_bags(demo):
    say(demo, "Lot 14, Ramesh Patidar, gehu, 2240 rupaye, Gupta Traders")
    d = say(demo, "लॉट 14 वजन 40 कट्टे 21 क्विंटल 35 किलो")
    assert d["lot"]["bags"] == 40 and d["lot"]["net_weight_qtl"] == 21.35
    assert d["lot"]["state"] == "TULAI_RECONCILED"
