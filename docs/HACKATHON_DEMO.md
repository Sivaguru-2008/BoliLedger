# Hackathon demo (6–7 minutes)

This exact sequence is executed by `tests/test_demo_script.py` on every CI run with cloud AI
disabled, so the inputs and expected results below are verified, not aspirational.

## Before you present

| Check | How |
|---|---|
| App starts | `.\.venv\Scripts\python.exe -m uvicorn backend.main:app --port 8000`, open <http://localhost:8000> |
| Database | Top bar shows `Local SQLite` or `Supabase Postgres`; `/api/health` shows `"db_ok": true` |
| AI mode | Top bar shows the active engines, e.g. `Wispr Flow speech-to-text + local parser` or `Local parser (no cloud speech key)`. For a Wispr Flow judging panel, run with `WISPR_API_KEY` set. |
| Wispr key | `WISPR_API_KEY` must be set in `.env` (from Wispr's developer platform). **As of 2026-11-30 it is empty in this machine's `.env`, so the mic uses Gemini, not Wispr.** |
| Wispr live check | `python scripts/wispr_smoke_test.py recording.wav hi-IN` sends one recording through the real pipeline and prints Wispr's transcript and what was saved. Then in the app: tap **Speak**, say step 4's command, and confirm the provider tag reads `wispr+local` (or `wispr+gemini`). Do both on the venue network. |
| Browser | Chrome or Edge, microphone permission granted, volume on |
| Clean state | Open **Indore APMC (Demo)** → **Reset** (restores lots 14, 15, 16, the sample registry and default fees, so the script can be rehearsed and replayed) |
| Rehearsal | `pytest -q tests/test_demo_script.py` passes |

**Internet / API dependencies**

| Feature | Needs internet? |
|---|---|
| Typed commands, number parsing, safety gate, settlement, receipt, Tally XML, CSV | No (local server only) |
| Mic button with `GEMINI_API_KEY` / `WISPR_API_KEY` set | Yes — audio goes to Gemini / Wispr |
| Mic button without keys (browser speech recognition) | Yes in Chrome/Edge — the browser sends audio to its own cloud service |
| Spoken replies | Browser TTS works offline on most systems; Sarvam TTS needs internet |
| Supabase | Yes, if `DATABASE_URL` is set |
| Google Fonts | Falls back to system fonts offline |

## Script

All commands can be **spoken** (mic button) or **typed** into the dock and submitted. Say which
you are doing — typed input goes through the same parser as a speech transcript, but it is not
speech recognition.

1. **Open the app** → choose **Indore APMC (Demo)** → **Reset**.
   *Point out:* three gate-entry lots, KPI strip, workspace selector (each mandi is isolated).

2. **Registry & Rates tab** → add:
   - Farmer `Murugan`, Tamil `முருகன்`, aliases `murugan`
   - Buyer `Kaveri Exports`, Tamil `காவேரி எக்ஸ்போர்ட்ஸ்`, aliases `kaveri`
   - Crop `Tomato`, Tamil `தக்காளி`, aliases `tomato, tamatar, thakkali`, modal min `1200`, max `2400`

   *Point out:* the modal band is what powers the safety gate; names/aliases ground recognition.

3. **+ New Lot**: lot `20`, farmer `Murugan`, crop `Tomato`, bags `20`.

4. **Boli (Hinglish) — the Wispr Flow moment:** tap **Speak** and say
   `Lot 20, Murugan, tamatar, atharah sau rupaye, Kaveri Exports`
   → Lot 20 **Bid Locked**, ₹1,800.00 / 100 kg.
   *Point out:* the banner's provider tag `wispr+…` and the transcript Wispr returned. Wispr was
   given this mandi's registry as its dictionary, so "Murugan" and "Kaveri Exports" come back
   spelled as registered; "atharah sau" is then parsed to 1800 deterministically and checked
   against Tomato's band before anything is saved. (Without a Wispr key, type the same line.)

5. **Suspicious rate:** `Lot 15, Ganesh Jadhav, pyaz, baais hazar rupaye, Mahalaxmi Exports`
   → Lot 15 **Needs Price Check**, reply *"Rate 22000 ya 2200? Rate ke saath confirm karein."*
   Onion's band is ₹1,200–₹2,600, so ₹22,000 is held. No bill is shown for this lot.

6. **Show the gate holding:** there is no Finalize button on lot 15; the API refuses to finalize it.

7. **Confirm the corrected rate** (either):
   - say `Lot 15 haan 2200`, or
   - tap **Confirm ₹2,200.00** on the card.
   → Lot 15 **Bid Locked** at ₹2,200.00. *A bare "haan" is not accepted for a rate: it would be
   ambiguous between 22000 and 2200.*

8. **Tulai:** `Lot 20 weight, 20 bags, 10 quintal net` → **Weighed · Ready to Settle**.

9. **Settlement on the card** (default fees: APMC 1.5 %, RDF 0.5 %, aadat 2 % + 5 % GST, hamali ₹8 and tulai ₹4 per bag):

   | Line | Calculation | Amount |
   |---|---|---|
   | Gross (0 % GST) | 10 qtl × ₹1,800 | ₹18,000.00 |
   | Hamali + tulai | 20 × (8 + 4) | −₹240.00 |
   | **Farmer payable** | | **₹17,760.00** |
   | APMC + RDF | 270.00 + 90.00 | |
   | Aadat + GST | 360.00 + 18.00 | |
   | **Buyer invoice** | 18,000 + 270 + 90 + 360 + 18 | **₹18,738.00** |

10. **Step 4: Finalize & Create Receipt** → confirm → receipt shows *शुद्ध देय राशि ₹17,760.00*.
    *Point out:* the lot is now locked; editing, re-settling, splitting or deleting it is refused.

11. **Share on WhatsApp / Print Slip** (switch language to TA to show the Tamil *Vivasayi Patti*;
    reopening a receipt reads the stored figures and never recalculates).

12. **Export Tally XML** → journal voucher: buyer debit ₹18,738.00 against farmer, APMC/RDF,
    aadat, GST and labour credits; the voucher balances to zero (the server refuses to export one
    that does not).

Optional (Tamil): switch to **TA / தமிழ்** and say
`லாட் 14, ரமேஷ் பாடிதார், கோதுமை, இரண்டாயிரத்து இருநூற்று நாற்பது ரூபாய், குப்தா டிரேடர்ஸ்`
→ Lot 14 at ₹2,240.00 with a Tamil spoken reply.

## If something fails during the demo

| Problem | Recovery |
|---|---|
| Gemini slow or failing (mic shows an error, replies take > 5 s) | Type the same command. Text extraction falls back to the local parser automatically when Gemini fails. For a fully local demo restart with `BOLILEDGER_DISABLE_AI=1`; the top bar then says *Local NLP* — say so. |
| No internet at all | Run locally with `BOLILEDGER_USE_SQLITE=1 BOLILEDGER_DISABLE_AI=1`; type commands. Everything in the script works. Do not present typed input as live speech recognition. |
| Browser speech recognition mishears | Correct the text in the input box before submitting, or type. |
| Supabase unreachable (`503`) | Restart with `BOLILEDGER_USE_SQLITE=1`. |
| Demo data in a bad state | **Reset** (demo workspace only). |
| A lot shows "Needs Price Check" unexpectedly | That is the gate working; use the card's Confirm or type the value and **Save**. |

## Known demo risks

* Mic in a noisy hall: rely on the typed path for the money-critical steps if recognition is poor.
* The demo workspace has no PIN by design, so anyone on the same deployment can reset it.
* Gemini model names (`gemini-3.5-flash`) must be valid for the key used; check `/api/health`
  and one spoken command before presenting.

## Submission checklist

| Item | Status |
|---|---|
| Code, README, setup steps, architecture and API docs | Done in this repository |
| Automated tests (160) and CI workflow | Done; CI runs once the branch is pushed |
| Screenshots of the current UI (`docs/screenshots/`) | Done (2026-11-30) |
| Wispr Flow integration matches the documented API | Done; request schema covered by tests |
| **Wispr API key** | **You:** create one and add `WISPR_API_KEY=` to `.env` (currently empty) |
| **Live Wispr call** | **You (or ask Claude):** `python scripts/wispr_smoke_test.py recording.wav` — not yet run, because no key is set |
| **Code pushed to the public repository** | **You:** commit and push branch `chore/production-readiness`, then merge to `main` |
| **Demo video** (most hackathons require one; keep it under 3 minutes) | **You:** record steps 1, 4–5, 7–10 and 12 of this script |
| **Hosted link** (if required) | **You:** deploy with `render.yaml` and set `DATABASE_URL` (see DEPLOYMENT.md) |
| **Licence** (if the rules require open source) | **You:** choose one; none is included |
| **Event rules** | **You:** check team size, deadline, required tags/forms, and whether the project must be built *with* Wispr Flow dictation (if so, keep a short screen clip of you dictating) |
