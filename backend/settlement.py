from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any, Dict, Optional
from xml.sax.saxutils import escape

PAISE = Decimal("0.01")
WEIGHT_PLACES = Decimal("0.001")  # 1/1000 quintal = 0.1 kg
GST_RATE_ON_AADAT = Decimal("0.05")


class SettlementInputError(ValueError):
    """Raised when settlement inputs are not physically or financially valid."""


def _dec(value: Any, name: str) -> Decimal:
    try:
        d = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise SettlementInputError(f"{name} must be a number") from None
    if not d.is_finite():
        raise SettlementInputError(f"{name} must be a finite number")
    if d < 0:
        raise SettlementInputError(f"{name} cannot be negative")
    return d


def _money(d: Decimal) -> Decimal:
    return d.quantize(PAISE, rounding=ROUND_HALF_UP)


def compute_settlement(
    net_weight_qtl: float,
    deduction_kg: float,
    rate_per_qtl: float,
    bags: int,
    apmc_fee_pct: float = 1.5,
    rdf_cess_pct: float = 0.5,
    aadat_pct: float = 2.0,
    hamali_per_bag: float = 8.0,
    tulai_per_bag: float = 4.0,
    apply_gst_on_aadat: bool = True,
) -> Dict[str, Any]:
    """
    Deterministic settlement for one lot.

    - Billable weight = net weight - cut (kg / 100), kept to 0.001 quintal.
    - Gross produce value = billable weight x rate; raw produce carries 0 % GST.
    - APMC market fee and RDF cess are percentages of gross, charged to the buyer (non-GST).
    - Aadat (commission) is a percentage of gross, charged to the buyer; 5 % GST on it
      when ``apply_gst_on_aadat`` is set.
    - Hamali and tulai are per-bag charges deducted from the farmer.

    Arithmetic is done in Decimal. Every line item is rounded to the paisa with
    ROUND_HALF_UP and totals are sums of the rounded line items, so the receipt,
    the stored record and the Tally voucher always add up exactly.

    Raises SettlementInputError for negative inputs or a cut larger than the net weight.
    """
    net_qtl = _dec(net_weight_qtl, "net_weight_qtl")
    cut_kg = _dec(deduction_kg, "deduction_kg")
    rate = _dec(rate_per_qtl, "rate_per_qtl")
    bag_count = _dec(bags, "bags")
    if bag_count != bag_count.to_integral_value():
        raise SettlementInputError("bags must be a whole number")
    apmc_pct = _dec(apmc_fee_pct, "apmc_fee_pct")
    rdf_pct = _dec(rdf_cess_pct, "rdf_cess_pct")
    aadat_rate = _dec(aadat_pct, "aadat_pct")
    hamali = _dec(hamali_per_bag, "hamali_per_bag")
    tulai = _dec(tulai_per_bag, "tulai_per_bag")
    for name, pct in (("apmc_fee_pct", apmc_pct), ("rdf_cess_pct", rdf_pct), ("aadat_pct", aadat_rate)):
        if pct > 100:
            raise SettlementInputError(f"{name} cannot exceed 100")

    cut_qtl = cut_kg / Decimal(100)
    if cut_qtl > net_qtl:
        raise SettlementInputError("deduction_kg cannot exceed the net weight")

    billable = (net_qtl - cut_qtl).quantize(WEIGHT_PLACES, rounding=ROUND_HALF_UP)
    gross = _money(billable * rate)

    apmc_fee = _money(gross * apmc_pct / 100)
    rdf_cess = _money(gross * rdf_pct / 100)
    aadat = _money(gross * aadat_rate / 100)
    gst_on_aadat = _money(aadat * GST_RATE_ON_AADAT) if apply_gst_on_aadat else Decimal("0.00")

    hamali_charge = _money(bag_count * hamali)
    tulai_charge = _money(bag_count * tulai)
    farmer_deductions = hamali_charge + tulai_charge

    net_farmer = gross - farmer_deductions
    buyer_total = gross + apmc_fee + rdf_cess + aadat + gst_on_aadat

    return {
        "billable_weight_qtl": float(billable),
        "gross_produce_value_exempt": float(gross),
        "produce_gst_rate": "0% (Exempt - Notif. 12/2017-CT)",
        "apmc_market_fee_non_gst": float(apmc_fee),
        "rdf_cess_non_gst": float(rdf_cess),
        "aadat_commission": float(aadat),
        "gst_on_aadat_sac9986": float(gst_on_aadat),
        "hamali_charge": float(hamali_charge),
        "tulai_charge": float(tulai_charge),
        "total_farmer_deductions": float(farmer_deductions),
        "net_farmer_payable": float(net_farmer),
        "net_buyer_receivable": float(buyer_total),
    }


def _voucher_date(lot: Dict[str, Any]) -> str:
    """Voucher date is the settlement date, not the export date.

    Finalized lots are immutable, so ``updated_at`` of a FINALIZED lot is its finalization time.
    """
    stamp: Optional[str] = lot.get("updated_at")
    if stamp:
        try:
            return datetime.fromisoformat(str(stamp)).strftime("%Y%m%d")
        except ValueError:
            pass
    return datetime.now().strftime("%Y%m%d")


def generate_tally_xml(lot: Dict[str, Any]) -> str:
    """Generate a valid Tally Prime Import Voucher XML for the finalized mandi lot."""
    s = lot.get("settlement", {})
    date_str = _voucher_date(lot)
    buyer = escape(lot.get("buyer_name", "Mandi Buyer"))
    farmer = escape(lot.get("farmer_name", "Mandi Farmer"))
    crop = escape(lot.get("crop_name", "Agri Produce"))
    lot_id = lot.get("lot_id", 0)

    def amt(key: str) -> Decimal:
        return _money(Decimal(str(s.get(key, 0) or 0)))

    buyer_total = amt("net_buyer_receivable")
    farmer_net = amt("net_farmer_payable")
    apmc_fee = amt("apmc_market_fee_non_gst") + amt("rdf_cess_non_gst")
    aadat = amt("aadat_commission")
    gst_aadat = amt("gst_on_aadat_sac9986")
    labor = amt("total_farmer_deductions")
    if buyer_total != farmer_net + apmc_fee + aadat + gst_aadat + labor:
        raise ValueError(f"Tally voucher for lot {lot_id} does not balance; refusing to export.")

    return f"""<?xml version="1.0" encoding="UTF-8"?>
<ENVELOPE>
  <HEADER>
    <TALLYREQUEST>Import Data</TALLYREQUEST>
  </HEADER>
  <BODY>
    <IMPORTDATA>
      <REQUESTDESC>
        <REPORTNAME>Vouchers</REPORTNAME>
      </REQUESTDESC>
      <REQUESTDATA>
        <TALLYMESSAGE xmlns:UDF="TallyUDF">
          <VOUCHER VCHTYPE="Journal" ACTION="Create">
            <DATE>{date_str}</DATE>
            <NARRATION>BoliLedger Lot #{lot_id} | {crop} | {lot.get('bags', 0)} Bags | {s.get('billable_weight_qtl', 0)} Qtl @ Rs.{float(lot.get('rate_per_qtl', 0)):.2f}/Qtl</NARRATION>
            <ALLLEDGERENTRIES.LIST>
              <LEDGERNAME>{buyer} (Buyer A/c)</LEDGERNAME>
              <ISDEEMEDPOSITIVE>Yes</ISDEEMEDPOSITIVE>
              <AMOUNT>-{buyer_total:.2f}</AMOUNT>
            </ALLLEDGERENTRIES.LIST>
            <ALLLEDGERENTRIES.LIST>
              <LEDGERNAME>{farmer} (Kisan Patti A/c)</LEDGERNAME>
              <ISDEEMEDPOSITIVE>No</ISDEEMEDPOSITIVE>
              <AMOUNT>{farmer_net:.2f}</AMOUNT>
            </ALLLEDGERENTRIES.LIST>
            <ALLLEDGERENTRIES.LIST>
              <LEDGERNAME>APMC Market Fee &amp; RDF (Non-GST)</LEDGERNAME>
              <ISDEEMEDPOSITIVE>No</ISDEEMEDPOSITIVE>
              <AMOUNT>{apmc_fee:.2f}</AMOUNT>
            </ALLLEDGERENTRIES.LIST>
            <ALLLEDGERENTRIES.LIST>
              <LEDGERNAME>Aadat Commission Income (SAC 9986)</LEDGERNAME>
              <ISDEEMEDPOSITIVE>No</ISDEEMEDPOSITIVE>
              <AMOUNT>{aadat:.2f}</AMOUNT>
            </ALLLEDGERENTRIES.LIST>
            <ALLLEDGERENTRIES.LIST>
              <LEDGERNAME>Output GST @ 5% on Aadat</LEDGERNAME>
              <ISDEEMEDPOSITIVE>No</ISDEEMEDPOSITIVE>
              <AMOUNT>{gst_aadat:.2f}</AMOUNT>
            </ALLLEDGERENTRIES.LIST>
            <ALLLEDGERENTRIES.LIST>
              <LEDGERNAME>Hamali &amp; Tulai Payable</LEDGERNAME>
              <ISDEEMEDPOSITIVE>No</ISDEEMEDPOSITIVE>
              <AMOUNT>{labor:.2f}</AMOUNT>
            </ALLLEDGERENTRIES.LIST>
          </VOUCHER>
        </TALLYMESSAGE>
      </REQUESTDATA>
    </IMPORTDATA>
  </BODY>
</ENVELOPE>
"""


def build_whatsapp_patti_text(lot: Dict[str, Any], lang: str = "hi-IN") -> str:
    s = lot.get("settlement", {})
    if lang.startswith("ta"):
        return (
            f"🧾 *விவசாயி பட்டி (Kisan Patti) — BoliLedger*\n"
            f"லாட் எண் (Lot): #{lot['lot_id']} | பயிர்: {lot['crop_name']}\n"
            f"விவசாயி (Farmer): {lot['farmer_name']}\n"
            f"வாங்குபவர் (Buyer): {lot['buyer_name']}\n"
            f"விலை (Rate): ₹{lot['rate_per_qtl']:,.2f} / குவிண்டால்\n"
            f"நிகர எடை (Billable Weight): {s.get('billable_weight_qtl', 0)} குவிண்டால் ({lot['bags']} மூட்டை)\n"
            f"மொத்த மதிப்பு (Gross, 0% GST): ₹{s.get('gross_produce_value_exempt', 0):,.2f}\n"
            f"கூலி + எடை கட்டணம் (Hamali + Tulai): -₹{s.get('total_farmer_deductions', 0):,.2f}\n"
            f"-----------------------------\n"
            f"✅ *நிகர விவசாயி தொகை (Net Farmer Payable): ₹{s.get('net_farmer_payable', 0):,.2f}*"
        )
    if lang.startswith("mr"):
        return (
            f"🧾 *शेतकरी पट्टी (Shetkari Patti) — BoliLedger*\n"
            f"लॉट क्र. (Lot): #{lot['lot_id']} | पीक: {lot['crop_name']}\n"
            f"शेतकरी (Farmer): {lot['farmer_name']}\n"
            f"खरेदीदार (Buyer): {lot['buyer_name']}\n"
            f"दर (Rate): ₹{lot['rate_per_qtl']:,.2f} / क्विंटल\n"
            f"निव्वळ वजन (Billable Weight): {s.get('billable_weight_qtl', 0)} क्विंटल ({lot['bags']} पोती)\n"
            f"एकूण रक्कम (Gross, 0% GST): ₹{s.get('gross_produce_value_exempt', 0):,.2f}\n"
            f"हमाली + तोलाई कपात: -₹{s.get('total_farmer_deductions', 0):,.2f}\n"
            f"-----------------------------\n"
            f"✅ *शेतकऱ्यास देय रक्कम (Net Farmer Payable): ₹{s.get('net_farmer_payable', 0):,.2f}*"
        )
    return (
        f"🧾 *किसान पट्टी (Kisan Patti) — BoliLedger*\n"
        f"लॉट नं. (Lot): #{lot['lot_id']} | फसल: {lot['crop_name']}\n"
        f"किसान (Farmer): {lot['farmer_name']}\n"
        f"खरीदार (Buyer): {lot['buyer_name']}\n"
        f"भाव (Rate): ₹{lot['rate_per_qtl']:,.2f} / क्विंटल\n"
        f"वजन (Billable Weight): {s.get('billable_weight_qtl', 0)} क्विंटल ({lot['bags']} कट्टे)\n"
        f"कुल राशि (Gross, 0% GST): ₹{s.get('gross_produce_value_exempt', 0):,.2f}\n"
        f"हम्माली + तुलाई कटौती: -₹{s.get('total_farmer_deductions', 0):,.2f}\n"
        f"-----------------------------\n"
        f"✅ *शुद्ध देय राशि (Net Farmer Payable): ₹{s.get('net_farmer_payable', 0):,.2f}*"
    )
