from datetime import datetime
from typing import Dict, Any
from xml.sax.saxutils import escape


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
    100% Deterministic 3-Bucket APMC & GST Settlement Engine.
    - Bucket 1: Raw Agricultural Produce -> 0% GST (Notification 12/2017-CT Rate)
    - Bucket 2: APMC Market Fee & RDF -> 0% GST (Section 7(2)(b) CGST Act)
    - Bucket 3: Arhtiya Commission (Aadat) -> 5% GST under SAC 9986 (if turnover > Rs 20L)
    """
    billable_weight_qtl = max(0.0, round(net_weight_qtl - (deduction_kg / 100.0), 3))
    gross_produce_value = round(billable_weight_qtl * rate_per_qtl, 2)

    # Bucket 2: Statutory APMC Levies (Non-GST)
    apmc_market_fee = round(gross_produce_value * (apmc_fee_pct / 100.0), 2)
    rdf_cess = round(gross_produce_value * (rdf_cess_pct / 100.0), 2)

    # Bucket 3: Commission (SAC 9986)
    aadat_commission = round(gross_produce_value * (aadat_pct / 100.0), 2)
    gst_on_aadat = round(aadat_commission * 0.05, 2) if apply_gst_on_aadat else 0.0

    # Yard labor deductions (Farmer side)
    hamali_charge = round(bags * hamali_per_bag, 2)
    tulai_charge = round(bags * tulai_per_bag, 2)
    total_farmer_deductions = round(hamali_charge + tulai_charge, 2)

    net_farmer_payable = round(gross_produce_value - total_farmer_deductions, 2)
    net_buyer_receivable = round(
        gross_produce_value + apmc_market_fee + rdf_cess + aadat_commission + gst_on_aadat, 2
    )

    return {
        "billable_weight_qtl": billable_weight_qtl,
        "gross_produce_value_exempt": gross_produce_value,
        "produce_gst_rate": "0% (Exempt - Notif. 12/2017-CT)",
        "apmc_market_fee_non_gst": apmc_market_fee,
        "rdf_cess_non_gst": rdf_cess,
        "aadat_commission": aadat_commission,
        "gst_on_aadat_sac9986": gst_on_aadat,
        "hamali_charge": hamali_charge,
        "tulai_charge": tulai_charge,
        "total_farmer_deductions": total_farmer_deductions,
        "net_farmer_payable": net_farmer_payable,
        "net_buyer_receivable": net_buyer_receivable,
    }


def generate_tally_xml(lot: Dict[str, Any]) -> str:
    """Generate a valid Tally Prime Import Voucher XML for the finalized mandi lot."""
    s = lot.get("settlement", {})
    date_str = datetime.now().strftime("%Y%m%d")
    buyer = escape(lot.get("buyer_name", "Mandi Buyer"))
    farmer = escape(lot.get("farmer_name", "Mandi Farmer"))
    crop = escape(lot.get("crop_name", "Agri Produce"))
    lot_id = lot.get("lot_id", 0)

    buyer_total = s.get("net_buyer_receivable", 0.0)
    farmer_net = s.get("net_farmer_payable", 0.0)
    apmc_fee = s.get("apmc_market_fee_non_gst", 0.0) + s.get("rdf_cess_non_gst", 0.0)
    aadat = s.get("aadat_commission", 0.0)
    gst_aadat = s.get("gst_on_aadat_sac9986", 0.0)
    labor = s.get("total_farmer_deductions", 0.0)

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
            <NARRATION>BoliLedger Lot #{lot_id} | {crop} | {lot.get('bags', 0)} Bags | {s.get('billable_weight_qtl', 0)} Qtl @ Rs.{lot.get('rate_per_qtl', 0)}/Qtl</NARRATION>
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
            f"கூலி + எடை கழிவு: -₹{s.get('total_farmer_deductions', 0):,.2f}\n"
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
