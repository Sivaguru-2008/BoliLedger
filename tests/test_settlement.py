"""Settlement arithmetic with independently worked expected values.

Each expected figure was computed by hand from the formula in settlement.compute_settlement
(line items rounded to the paisa, ROUND_HALF_UP; totals are sums of rounded lines) and is
written out in the comments, so a wrong code change cannot "agree with itself".
"""
import re
from decimal import Decimal

import pytest

from backend.settlement import (
    SettlementInputError,
    build_whatsapp_patti_text,
    compute_settlement,
    generate_tally_xml,
)


def test_standard_lot_default_fees():
    # 21.35 qtl - 2 kg = 21.33 qtl; 21.33 x 2240 = 47,779.20
    # APMC 1.5% = 716.688 -> 716.69 | RDF 0.5% = 238.896 -> 238.90
    # Aadat 2% = 955.584 -> 955.58 | GST 5% of 955.58 = 47.779 -> 47.78
    # Hamali 42 x 8 = 336 | Tulai 42 x 4 = 168 | deductions 504
    s = compute_settlement(net_weight_qtl=21.35, deduction_kg=2, rate_per_qtl=2240, bags=42)
    assert s["billable_weight_qtl"] == 21.33
    assert s["gross_produce_value_exempt"] == 47779.20
    assert s["apmc_market_fee_non_gst"] == 716.69
    assert s["rdf_cess_non_gst"] == 238.90
    assert s["aadat_commission"] == 955.58
    assert s["gst_on_aadat_sac9986"] == 47.78
    assert s["hamali_charge"] == 336.00
    assert s["tulai_charge"] == 168.00
    assert s["total_farmer_deductions"] == 504.00
    assert s["net_farmer_payable"] == 47275.20  # 47,779.20 - 504
    assert s["net_buyer_receivable"] == 49738.15  # 47,779.20 + 716.69 + 238.90 + 955.58 + 47.78


def test_gst_disabled_removes_only_gst():
    s = compute_settlement(21.35, 2, 2240, 42, apply_gst_on_aadat=False)
    assert s["gst_on_aadat_sac9986"] == 0.0
    assert s["aadat_commission"] == 955.58
    assert s["net_buyer_receivable"] == 49690.37  # 49,738.15 - 47.78


def test_custom_fee_schedule():
    # 10 qtl x 1800 = 18,000; APMC 1% = 180; RDF 0; Aadat 3% = 540; GST 5% = 27
    # Hamali 20 x 10 = 200; Tulai 20 x 5 = 100
    s = compute_settlement(10, 0, 1800, 20, apmc_fee_pct=1.0, rdf_cess_pct=0.0, aadat_pct=3.0,
                           hamali_per_bag=10, tulai_per_bag=5)
    assert s["net_farmer_payable"] == 17700.00
    assert s["net_buyer_receivable"] == 18747.00  # 18,000 + 180 + 540 + 27


def test_half_up_rounding_on_exact_half_paisa():
    # 2% of 1,000.25 = 20.005 exactly -> 20.01 (binary float + round() gave 20.00)
    # APMC 1.5% = 15.00375 -> 15.00 | RDF 0.5% = 5.00125 -> 5.00 | GST 5% of 20.01 = 1.0005 -> 1.00
    s = compute_settlement(1, 0, 1000.25, 0)
    assert s["aadat_commission"] == 20.01
    assert s["apmc_market_fee_non_gst"] == 15.00
    assert s["rdf_cess_non_gst"] == 5.00
    assert s["gst_on_aadat_sac9986"] == 1.00
    assert s["net_buyer_receivable"] == 1041.26


def test_fractional_weight_and_rate():
    # 12.345 qtl - 3.5 kg = 12.310 qtl; 12.31 x 2150.50 = 26,472.655 -> 26,472.66
    # APMC 397.0899 -> 397.09 | RDF 132.3633 -> 132.36 | Aadat 529.4532 -> 529.45
    # GST 26.4725 -> 26.47 | labour 25 x 12 = 300
    s = compute_settlement(12.345, 3.5, 2150.50, 25)
    assert s["billable_weight_qtl"] == 12.31
    assert s["gross_produce_value_exempt"] == 26472.66
    assert s["apmc_market_fee_non_gst"] == 397.09
    assert s["rdf_cess_non_gst"] == 132.36
    assert s["aadat_commission"] == 529.45
    assert s["gst_on_aadat_sac9986"] == 26.47
    assert s["net_farmer_payable"] == 26172.66
    assert s["net_buyer_receivable"] == 27558.03


def test_large_amounts_have_no_float_drift():
    # 1,000 qtl x 10,00,000 = 1,00,00,00,000; fees 1.5 cr + 0.5 cr + 2 cr + GST 0.1 cr
    s = compute_settlement(1000, 0, 1_000_000, 0)
    assert s["gross_produce_value_exempt"] == 1_000_000_000.00
    assert s["net_buyer_receivable"] == 1_041_000_000.00


def test_zero_weight_and_zero_rate_produce_zero_value():
    assert compute_settlement(0, 0, 2240, 0)["gross_produce_value_exempt"] == 0.0
    s = compute_settlement(10, 0, 0, 10)
    assert s["gross_produce_value_exempt"] == 0.0
    assert s["net_farmer_payable"] == -120.00  # labour is still owed: 10 x (8 + 4)


def test_cut_equal_to_weight_is_allowed_but_larger_is_rejected():
    assert compute_settlement(1, 100, 2000, 0)["billable_weight_qtl"] == 0.0
    with pytest.raises(SettlementInputError):
        compute_settlement(1, 100.5, 2000, 0)


@pytest.mark.parametrize("kwargs", [
    {"net_weight_qtl": -1},
    {"deduction_kg": -1},
    {"rate_per_qtl": -2240},
    {"bags": -50},
    {"bags": 2.5},
    {"apmc_fee_pct": -1},
    {"aadat_pct": 101},
    {"hamali_per_bag": -8},
    {"rate_per_qtl": float("nan")},
    {"rate_per_qtl": "abc"},
])
def test_invalid_inputs_are_rejected(kwargs):
    base = {"net_weight_qtl": 10, "deduction_kg": 0, "rate_per_qtl": 2000, "bags": 10}
    with pytest.raises(SettlementInputError):
        compute_settlement(**{**base, **kwargs})


def _lot(settlement, **extra):
    return {
        "lot_id": 14, "farmer_name": "Ramesh Patidar", "buyer_name": "Gupta & Sons <Traders>",
        "crop_name": "Wheat (Gehu)", "bags": 42, "rate_per_qtl": 2240.0,
        "updated_at": "2026-11-28T17:05:00", "settlement": settlement, **extra,
    }


@pytest.mark.parametrize("args", [
    (21.35, 2, 2240, 42), (12.345, 3.5, 2150.50, 25), (1, 0, 1000.25, 0), (1000, 0, 1_000_000, 0),
])
def test_tally_voucher_balances(args):
    xml = generate_tally_xml(_lot(compute_settlement(*args)))
    amounts = [Decimal(a) for a in re.findall(r"<AMOUNT>(-?[\d.]+)</AMOUNT>", xml)]
    assert len(amounts) == 6
    assert sum(amounts) == 0


def test_tally_voucher_uses_settlement_date_and_escapes_names():
    xml = generate_tally_xml(_lot(compute_settlement(21.35, 2, 2240, 42)))
    assert "<DATE>20261128</DATE>" in xml
    assert "Gupta &amp; Sons &lt;Traders&gt; (Buyer A/c)" in xml
    assert "<AMOUNT>-49738.15</AMOUNT>" in xml
    assert "<AMOUNT>47275.20</AMOUNT>" in xml


def test_tally_refuses_unbalanced_settlement():
    s = compute_settlement(21.35, 2, 2240, 42)
    s["net_farmer_payable"] += 1  # tampered / inconsistent record
    with pytest.raises(ValueError):
        generate_tally_xml(_lot(s))


@pytest.mark.parametrize("lang,marker", [("hi-IN", "किसान पट्टी"), ("ta-IN", "விவசாயி பட்டி"), ("mr-IN", "शेतकरी पट्टी")])
def test_receipt_text_shows_stored_figures(lang, marker):
    text = build_whatsapp_patti_text(_lot(compute_settlement(21.35, 2, 2240, 42)), lang=lang)
    assert marker in text
    assert "₹47,779.20" in text   # gross
    assert "-₹504.00" in text     # hamali + tulai
    assert "₹47,275.20" in text   # net payable
