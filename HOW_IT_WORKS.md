# BoliLedger — Complete User Guide, Navigation Map & Architecture Walkthrough

Welcome to **BoliLedger**, a voice-first agricultural market (*Mandi* / APMC) auction and weighment reconciliation web application built for **Hindi, Tamil, Hinglish, Tanglish, Marathi, and English**.

If you are brand new to this app, this guide walks you through **every screen, button, user flow, voice command, safety check, and backend engine**—with live screenshots of the prototype.

---

## 1. What Problem BoliLedger Solves (In Plain Words)

In an Indian APMC *Mandi*, every crop lot goes through two noisy, fast-moving stages:
1. **Stage 1 — *Boli* (Live Auction):** Auctioneers shout the Lot number, Farmer name, Crop, Winning Rate (₹/Quintal), and Buyer name.
2. **Stage 2 — *Tulai* (Weighbridge / Scale Reconciliation):** Later, workers weigh the bags and announce the bag count, net weight (Quintals + Kilos), and any moisture/dirt deduction (*Cut / Katoti / கழிவு*).

Typing this into spreadsheets causes billing delays and costly typos (like typing `₹22,000` instead of `₹2,200`). **BoliLedger** lets you **speak naturally in Hindi, Tamil, or English**, automatically checks prices against safety limits, calculates APMC + GST bills deterministically, and generates **Kisan / Vivasayi Patti** receipts and **Tally Prime XML** vouchers.

---

## 2. Navigation Map (How All Screens Connect)

```mermaid
flowchart TD
    Landing["Open App (/)"] -->|"No saved workspace"| WelcomeModal["Mandi Workspace Modal"]
    WelcomeModal -->|"Create clean workspace"| CustomMandi["Custom Mandi (?mandi=trichy-live)"]
    WelcomeModal -->|"Open sample demo"| DemoMandi["Demo Mandi (?mandi=default)"]

    CustomMandi --> Topbar["Topbar & Tab Navigation"]
    DemoMandi --> Topbar

    Topbar --> Tab1["Tab 1: Live Auction & Tulai"]
    Topbar --> Tab2["Tab 2: Registry & Rates"]
    Topbar --> OfflineBtn["Online / Offline toggle (local queue)"]

    Tab1 --> NewLot["+ New Lot Modal (GATE ENTRY)"]
    Tab1 --> VoiceDock["Bottom Voice Dock (Mic / Text / Language)"]
    VoiceDock -->|"BOLI spoken"| GateCheck{"Safety Gate (±20% Modal Band & Buyer)"}
    GateCheck -->|"Valid"| Locked["AUCTION LOCKED"]
    GateCheck -->|"Out of band / Missing"| Flagged["REVIEW FLAGGED (1-Tap / Inline Fix)"]
    Flagged -->|"User confirms or edits"| Locked

    Locked -->|"TULAI weight spoken"| Reconciled["TULAI RECONCILED (3-Bucket Math)"]
    Reconciled -->|"Tap Edit"| EditModal["Edit Lot Modal"]
    Reconciled -->|"Tap Finalize"| Finalized["FINALIZED (Immutable)"]
    Finalized --> PattiModal["Kisan / Vivasayi Patti Modal (WhatsApp + Tally XML + Print)"]

    Tab2 --> FeeForm["Mandi Fee & GST Settings"]
    Tab2 --> RegForm["Add Farmers, Buyers & Crops"]
```

---

## 3. Screen-by-Screen Walkthrough

### Screen 1: Opening or Creating Your Mandi Workspace

When a new user opens the website (`/`), BoliLedger opens the **Open or Create Mandi Workspace** dialog automatically so different markets or traders never overwrite each other's data.

![Open or Create Mandi Workspace Modal](docs/screenshots/01_workspace_welcome.jpg)

**How to use it:**
- **Switch to an existing Mandi:** Click a chip under **Available Workspaces** (e.g. `Indore APMC (Demo) (default)`). In production only the demo and your current workspace are listed; open others by typing their ID.
- **Create your own clean Mandi:**
  1. Enter a URL-safe **Workspace ID** (e.g., `koyambedu-chennai`).
  2. Enter a **Display Name** (e.g., `Koyambedu Market Chennai`).
  3. Set a **Workspace PIN** (4–12 digits; required when the server runs with `APP_ENV=production`).
  4. Leave **"Initialize with starter registry and lots"** **unchecked** for real business use (starts completely empty), or check it to preload sample farmers, buyers and crops.
  5. Click **Open / Create Workspace**. Your browser URL updates to `/?mandi=your-id` so you can bookmark or share it on any phone or laptop.
- You can switch workspaces anytime with the workspace button (house icon and ID) in the top-right header.

---

### Screen 2: Live Dashboard, Voice Banner & Safety Gate

This is the main workspace where auctions and weighments happen in real time.

![Live Dashboard and Safety Gate](docs/screenshots/02_dashboard_and_safety_gate.jpg)

#### Top Header Bar
- **Left (`BL` Badge):** Shows the active Mandi name, connected database (`Supabase Postgres` or `Local SQLite`), and the active speech/language engines, e.g. `Wispr Flow speech-to-text + local parser`, `Wispr Flow speech-to-text + Gemini`, `Gemini`, or `Local parser (no cloud speech key)`.
- **Right Controls:**
  - `default` (house icon): Opens the Workspace Switcher.
  - `● Online` / `● Offline`: Simulates network loss. Entries made offline are saved on the device for that workspace and shown in an **Offline Queue** bar; **Sync Now** sends them in order once the connection returns (they are parsed at that point, not offline).
  - `↻ Reset` *(visible in `default` demo workspace only)*: Restores the 3 sample lots, the sample registry and the default fee schedule, so a demo can be replayed with identical results.

#### Navigation Tabs & KPI Cards
- **Three Tabs:**
  1. **Auction & Weighment** (`लाइव बोली और तुलाई` / `நேரடி ஏலம் & எடை`)
  2. **Registry & Rates** (`मंडी रजिस्ट्री और दरें` / `மண்டி பதிவேடு & கட்டணம்`)
  3. **Reports & Audit** — daily totals, CSV export and the voice-event audit trail
- **4 KPI Cards:** **Active Lots**, **Auction / Weighed**, **Needs Review**, and **Settled Payable (₹)**.

#### Voice Feedback Banner
Whenever you speak or send text, the blue **Voice Banner** appears immediately showing:
- **Stage Badge:** `STAGE: BOLI`, `STAGE: TULAI`, `STAGE: QUERY`, or `STAGE: UNCLEAR`.
- **Provider Badge:** e.g. `local`, `gemini`, `wispr+local`, `wispr+gemini`, `gemini-audio` (which engines handled the input).
- **Confidence %** and **Heard (`सुना गया:` / `கேட்டது:`)** transcript.
- **🔊 Voice Reply:** Concise confirmation spoken aloud in Hindi, Tamil, or English via browser speech synthesis.

#### Zero Silent Financial Error Gate (`REVIEW FLAGGED`)
Look at **Lot #15 • Onion (Pyaz)** in the screenshot above:
- Someone spoke `"baais hazar rupaye"` (`₹22,000`) instead of `₹2,200` for Onion (whose active modal band is `₹1,200–₹2,600`).
- Because `₹22,000` is outside **±20%** of today's modal band, BoliLedger **refuses to lock it silently**. Instead, it marks the lot **`REVIEW FLAGGED`**, asks `Rate 22000 ya 2200?`, and shows:
  - A 1-tap **`✓ Confirm ₹2200`** button (when a clear suggestion exists), AND
  - An inline input box + **`Save`** button so you can enter *any* exact rate or buyer manually.
- By voice, confirm **with the value**: `haan 2200` (or `Lot 15 haan 2200` when more than one lot is waiting). A bare `haan` is not accepted for a rate because it would be ambiguous between the two numbers.
- A flagged lot shows no bill and cannot be finalized until it is confirmed. Rates for crops that are not in the registry are also held for confirmation, because they cannot be checked against a band.
- If the farmer or crop you say contradicts the lot's gate entry (e.g. *Lot 14, Mahesh…* when lot 14 is Ramesh's), nothing is saved and you are asked to check the lot number.

---

### Screen 3: Stage 2 Tulai, 3-Bucket Math & Kisan/Vivasayi Patti Modal

Once a lot is `AUCTION LOCKED` and weighed (via Stage 2 voice command or the **`✎ Edit`** button), it transitions to **`TULAI RECONCILED`** and computes the deterministic 3-bucket APMC/GST breakdown:

- **Bucket 1 — Raw Agricultural Produce (0% GST Exempt):** `Billable Weight (Net Qtl - Cut Kg/100) × Rate/Qtl`
- **Bucket 2 — Statutory APMC Fee & RDF Cess (0% GST):** Charged to buyer based on your Mandi Fee Settings.
- **Bucket 3 — *Aadat* Commission + 5% GST (SAC 9986):** Charged to buyer; yard labor (**Hamali + Tulai**) is deducted from the farmer's gross value to produce **Net Farmer Payable**.

Clicking **`Step 4: Finalize & Create Receipt`** locks the lot permanently as **`FINALIZED`** and opens the receipt modal. A finalized lot cannot be edited, re-settled, split or deleted; reopening its receipt shows the stored figures even if fee settings change later:

![Kisan Patti Modal with WhatsApp and Tally Export](docs/screenshots/03_kisan_patti_modal.jpg)

**Actions inside the Patti Modal:**
- **Share on WhatsApp:** Opens `wa.me` pre-filled with the formatted Hindi (*किसान पट्टी*) or Tamil (*விவசாயி பட்டி*) receipt.
- **Export Tally XML:** Downloads a valid **Tally Prime Journal Voucher XML** (`<ENVELOPE><BODY>...<TALLYMESSAGE>`) ready to import into Tally accounting.
- **Print Slip:** Opens your browser print dialog.

---

### Screen 4: Registry & Rates Tab (No Hardcoded Data)

Switch to **Registry & Rates** to configure your market's exact rules and live directory (stored in SQLite or Supabase PostgreSQL):

![Registry and Rates Tab](docs/screenshots/04_registry_and_rates.jpg)

1. **Mandi Fee & GST Settings:** Customize your **Mandi Display Name**, **APMC Fee (%)**, **RDF Cess (%)**, **Aadat Commission (%)**, **Hamali / Bag (₹)**, **Tulai / Bag (₹)**, and **Apply 5% GST on Aadat (SAC 9986)**, then click **Save Settings**. Every future settlement uses these live rates.
2. **Add Farmer, Buyer, or Crop to Live Registry:**
   - Choose `Farmer`, `Buyer`, or `Crop`.
   - Enter the **Canonical Name**, optional **Hindi Name**, **Tamil Name**, **Spoken Aliases** (comma-separated spellings/nicknames), and **Phone**.
   - For **Crops**, also set **Modal Min ₹/Qtl** and **Modal Max ₹/Qtl**—this automatically powers the ±20% Safety Gate for that crop!
3. **Live Directory Columns:** View counts and delete entries anytime across **Farmers**, **Buyers**, and **Crops & Modal Bands**.

---

### Screen 5: Tamil (`ta-IN`) on a Phone, and Status Queries

BoliLedger adapts the entire interface—navigation tabs, KPI cards, buttons, voice recognition, TTS spoken replies, and *Vivasayi Patti* receipts—when you select **`TA / தமிழ் (Tamil)`** in the bottom-left dropdown:

![Tamil UI on a phone](docs/screenshots/05_tamil_mobile.jpg)

Above: a Tamil Boli with Tamil number words (`நாலாயிரத்து ஐநூறு` → ₹4,500.00) and the buyer resolved from Tamil script, on a 375 px screen.

You can also **ask status questions** in any language (`STAGE: QUERY`); they read the ledger without changing any lot. In your own workspaces the **Reset** button is hidden:

![Read-only status query and settlement](docs/screenshots/06_query_and_settlement.jpg)

---

## 4. Step-by-Step: How to Use BoliLedger Day-to-Day

### Step A — Morning Setup (Once per Market / Day)
1. Open the app and select or create your **Mandi Workspace** (`🏪`).
2. Go to **Registry & Rates** and confirm your APMC/Aadat/Hamali percentages and active Farmers, Buyers, and Crops.
3. Back on **Live Auction & Tulai**, click **`+ New Lot`** (or `+ नया लॉट` / `+ புதிய லாட்`) as produce arrives at the gate (or simply announce the lot number, farmer, and crop directly by voice during auction).

### Step B — Bottom Voice Dock (3 Ways to Input)
At the bottom of the screen, you always have:
1. **Language Selector:** Switch between `HI / Hinglish`, `TA / தமிழ் (Tamil)`, `EN (India)`, and `MR / मराठी`.
2. **Text / Dictation Box + `Send`:** Type or use desktop dictation (such as **Wispr Flow**) and press `Enter`.
3. **Green Mic Button (`TAP TO SPEAK`):**
   - When Cloud AI (`GEMINI_API_KEY` or `WISPR_API_KEY`) is enabled and online, tapping it records **`16kHz` mono WAV audio** directly in any desktop or mobile browser and sends it to `/api/voice/audio`. Tap again to stop and process.
   - When offline or without cloud keys, it falls back to browser `SpeechRecognition` (Chrome/Edge) or local offline queuing.

### Step C — Example Voice Commands You Can Speak

| Intent | Language | Example Utterance | What Happens |
|---|---|---|---|
| **Stage 1: Boli** | Hinglish | `"Lot 14, Ramesh Patedar, gehu, baais sau chalis rupaye, Gupta Traders"` | Matches `Ramesh Patidar`, `Wheat (Gehu)`, `Gupta Traders`, locks at `₹2,240/Qtl` (`AUCTION LOCKED`). |
| **Stage 1: Boli** | Tamil | `"லாட் 201, வேல்முருகன், மஞ்சள், ஏழாயிரத்து ஐநூறு ரூபாய், காவேரி டிரேடர்ஸ்"` | After Velmurugan, turmeric (மஞ்சள்) and Kaveri Traders are in the registry: resolves the Tamil names and `7500`, opens and locks Lot #201, speaks a Tamil confirmation. A new lot number is only accepted together with a registered farmer and crop. |
| **Safety Gate** | Tanglish / Hinglish | `"Lot 15, Ganesh Jadhav, pyaz, baais hazar rupaye, Mahalaxmi Exports"` | Flags `₹22,000` outside Onion modal band (`REVIEW FLAGGED`) with 1-tap `₹2,200` confirmation + manual fix input. |
| **Stage 2: Tulai** | Tamil | `"லாட் 201 எடை, 25 மூட்டை, 12 குவிண்டால் 50 கிலோ நிகர"` | Sets 25 bags, 12.5 Qtl, computes 3-bucket APMC/GST math (`TULAI RECONCILED`). |
| **Stage 2: Tulai** | English / Hinglish | `"Lot 14 weight, 42 bags, 21 quintal 35 kilo net, 2 kilo cut"` | Sets 42 bags, 21.35 Qtl, 2 kg cut (`21.33 Qtl` billable), computes *Kisan Patti*. |
| **Live Query** | English / Tamil / Hindi | `"What is Lot 301 status?"` or `"லாட் 201 கணக்கு எவ்வளவு?"` | Reads back rate, weight, state, and net payable without modifying the database (`STAGE: QUERY`). |
| **Unrelated Speech** | Any | `"hello how are you"` | Safely flagged as `STAGE: UNCLEAR`; asks for a valid command without touching any lot. |

### Step D — Manual Edit, Finalize & Export
- Need to adjust a bag count, weight, or buyer before finalizing? Tap **`✎ Edit`** on any non-finalized lot card to update fields directly.
- Tap **`Step 4: Finalize & Create Receipt`** once weighment is complete to lock the record and share it on **WhatsApp**, export **Tally Prime XML**, or print.

---

## 5. Under the Hood (Technical Architecture & Files)

| File | Role |
|---|---|
| [backend/main.py](backend/main.py) | FastAPI REST API (`/api/workspace`, `/api/registry`, `/api/lots`, `/api/voice/process`, `/api/voice/audio`, `/api/lots/{id}/finalize`, `/api/lots/{id}/tally-xml`) and static frontend hosting. |
| [backend/database.py](backend/database.py) | Dual **Supabase PostgreSQL** (`psycopg` v3) + **SQLite** adapter with multi-mandi isolation (`mandi_id`) and live CRUD helpers. |
| [backend/ai_voice.py](backend/ai_voice.py) | Cloud voice pipeline: optional **Wispr Flow API** STT + **Gemini Flash** multimodal audio/text extraction grounded against the live DB registry, with automatic local fallback. |
| [backend/nlp_engine.py](backend/nlp_engine.py) | Deterministic Hindi/Hinglish/Tamil/Tanglish number normalizer, Unicode + phonetic fuzzy matcher, intent classifier, and ±20% APMC modal price-band safety gates. |
| [backend/settlement.py](backend/settlement.py) | Deterministic Decimal settlement (paisa, half-up), Hindi/Tamil/Marathi WhatsApp *Patti* builder, and Tally Prime XML generator that refuses unbalanced vouchers. |
| [backend/config.py](backend/config.py) | `APP_ENV` and the production start-up checks (`APP_SECRET`, CORS). |
| [frontend/index.html](frontend/index.html), [frontend/app.js](frontend/app.js), [frontend/styles.css](frontend/styles.css) | Single-page mobile-first UI with i18n (`EN`/`HI`/`TA`), `16kHz` WAV recorder, offline `localStorage` queue, and modals. |
| [tests/](tests/) | 160 `pytest` tests: hand-computed settlement figures, number parsing, safety gate, immutability, workspace isolation, security configuration, mocked AI validation and the demo script. See [docs/TESTING.md](docs/TESTING.md). |
| [Dockerfile](Dockerfile), [render.yaml](render.yaml), [requirements.txt](requirements.txt), [.env.example](.env.example) | Production packaging and deployment configuration. |

---

## 6. Quick Start & Running Tests

### Run Locally
```powershell
cd "BoliLedger-main"
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --reload --port 8000
```
Open **`http://localhost:8000`** in Chrome, Edge, or any mobile browser.

### Run Automated Tests
```powershell
cd "BoliLedger-main"
.\.venv\Scripts\python.exe -m pytest -v
```
