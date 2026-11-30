# BoliLedger v2.0 — Voice-First Mandi Auction & Weighment Reconciliation Prototype

## Quick Start
```powershell
cd C:\Users\hehe\.gemini\antigravity\scratch\boliledger_app
uvicorn backend.main:app --reload --port 8000
```
Open **http://localhost:8000** in Chrome or Edge.

## Run Automated Tests
```powershell
cd C:\Users\hehe\.gemini\antigravity\scratch\boliledger_app
pytest -v
```

## Core Features Implemented
- **Two-Stage Event-Sourced Voice Ledger:** Stage 1 (`AUCTION_LOCKED`) for live *Boli* + Stage 2 (`TULAI_RECONCILED`) for weighbridge reconciliation + `FINALIZED` immutable state.
- **Morning-Registry Contextual Biasing:** Phonetic/fuzzy entity resolution scoped to today's active farmers, buyers, and crops.
- **Zero Silent Financial Error Gate:** Flags any rate outside ±20% of today's APMC modal price band (e.g., ₹22,000 vs ₹2,200) for 1-tap/1-word confirmation.
- **Deterministic 3-Bucket APMC/GST Math:** 0% GST raw produce, 0% GST APMC fee/RDF, 5% GST on *Aadat* (SAC 9986).
- **Outputs:** Printable Hindi *Kisan Patti* + WhatsApp share link + valid **Tally Prime XML** voucher export + Offline store-and-forward queue.
