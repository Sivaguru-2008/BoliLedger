"""The exact sequence in docs/HACKATHON_DEMO.md, run end to end with cloud AI disabled.

If this test fails, the live demo script is wrong. Expected money values are worked out in
the demo document.
"""
import re
from decimal import Decimal


def say(client, text, lang="hi-IN"):
    r = client.post("/api/voice/process", json={"transcript": text, "lang": lang})
    assert r.status_code == 200, r.text
    return r.json()


def test_hackathon_demo_sequence(demo):
    c = demo
    # Step 3: register a farmer, a buyer and a crop with a modal price band, then a gate entry.
    for body in (
        {"entity_type": "FARMER", "canonical_name": "Murugan", "tamil_name": "முருகன்", "aliases": ["murugan"]},
        {"entity_type": "BUYER", "canonical_name": "Kaveri Exports", "tamil_name": "காவேரி எக்ஸ்போர்ட்ஸ்", "aliases": ["kaveri"]},
        {"entity_type": "CROP", "canonical_name": "Tomato", "tamil_name": "தக்காளி",
         "aliases": ["tomato", "tamatar", "thakkali"], "modal_min": 1200, "modal_max": 2400},
    ):
        r = c.post("/api/registry", json=body)
        assert r.status_code == 200, r.text  # Reset restores the registry, so these are new
    r = c.post("/api/lots", json={"lot_id": 20, "farmer_name": "Murugan", "crop_name": "Tomato", "bags": 20})
    assert r.status_code == 200, r.text

    # Step 4: Boli in Hinglish with spoken numbers.
    d = say(c, "Lot 20, Murugan, tamatar, atharah sau rupaye, Kaveri Exports")
    assert d["lot"]["state"] == "AUCTION_LOCKED" and d["lot"]["rate_per_qtl"] == 1800

    # Step 5-6: suspicious rate is held, and cannot be finalized.
    d = say(c, "Lot 15, Ganesh Jadhav, pyaz, baais hazar rupaye, Mahalaxmi Exports")
    assert d["lot"]["state"] == "REVIEW_FLAGGED"
    assert d["tts_text"].startswith("Rate 22000 ya 2200?")
    assert c.post("/api/lots/15/finalize").status_code == 409

    # Step 7: confirm the corrected rate by voice, naming the lot.
    d = say(c, "Lot 15 haan 2200")
    assert d["lot"]["state"] == "AUCTION_LOCKED" and d["lot"]["rate_per_qtl"] == 2200

    # Step 8-9: Tulai and deterministic settlement.
    d = say(c, "Lot 20 weight, 20 bags, 10 quintal net")
    s = d["lot"]["settlement"]
    assert d["lot"]["state"] == "TULAI_RECONCILED"
    assert s["gross_produce_value_exempt"] == 18000.00
    assert s["apmc_market_fee_non_gst"] == 270.00
    assert s["rdf_cess_non_gst"] == 90.00
    assert s["aadat_commission"] == 360.00
    assert s["gst_on_aadat_sac9986"] == 18.00
    assert s["total_farmer_deductions"] == 240.00
    assert s["net_farmer_payable"] == 17760.00
    assert s["net_buyer_receivable"] == 18738.00

    # Step 10-11: finalize and receipt.
    fin = c.post("/api/lots/20/finalize?lang=hi-IN")
    assert fin.status_code == 200
    assert "₹17,760.00" in fin.json()["whatsapp_text"]
    assert "₹17,760.00" in c.get("/api/lots/20/patti?lang=ta-IN").json()["whatsapp_text"]

    # Step 12: Tally voucher balances.
    xml = c.get("/api/lots/20/tally-xml").text
    amounts = [Decimal(a) for a in re.findall(r"<AMOUNT>(-?[\d.]+)</AMOUNT>", xml)]
    assert amounts[0] == Decimal("-18738.00") and sum(amounts) == 0

    # Optional Tamil step.
    d = say(c, "லாட் 14, ரமேஷ் பாடிதார், கோதுமை, இரண்டாயிரத்து இருநூற்று நாற்பது ரூபாய், குப்தா டிரேடர்ஸ்", lang="ta-IN")
    assert d["lot"]["rate_per_qtl"] == 2240 and d["tts_lang"] == "ta-IN"
