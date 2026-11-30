const urlParams = new URLSearchParams(window.location.search);
const hasExplicitMandi = Boolean(urlParams.get("mandi") || localStorage.getItem("boliledger_mandi"));
let currentMandiId = urlParams.get("mandi") || localStorage.getItem("boliledger_mandi") || "default";
let appState = {
  db_backend: "sqlite",
  gemini_enabled: false,
  wispr_enabled: false,
  sarvam_enabled: false,
  locked: false,
  settings: {},
  registry: { FARMER: [], BUYER: [], CROP: [] },
  lots: [],
  workspaces: [],
};

const lotsGrid = document.getElementById("lotsGrid");
const headerSubtitle = document.getElementById("headerSubtitle");
const workspaceBtn = document.getElementById("workspaceBtn");
const workspaceLabel = document.getElementById("workspaceLabel");
const voiceBanner = document.getElementById("voiceBanner");
const stageBadge = document.getElementById("stageBadge");
const providerBadge = document.getElementById("providerBadge");
const confBadge = document.getElementById("confBadge");
const rawTranscript = document.getElementById("rawTranscript");
const ttsFeedback = document.getElementById("ttsFeedback");
const pttBtn = document.getElementById("pttBtn");
const pttLabel = document.getElementById("pttLabel");
const liveTranscriptBar = document.getElementById("liveTranscriptBar");
const interimText = document.getElementById("interimText");
const micStatusNote = document.getElementById("micStatusNote");
const langSelect = document.getElementById("langSelect");
const manualVoiceInput = document.getElementById("manualVoiceInput");
const sendTextBtn = document.getElementById("sendTextBtn");
const offlineToggle = document.getElementById("offlineToggle");
const offlineQueueBar = document.getElementById("offlineQueueBar");
const queueCount = document.getElementById("queueCount");
const syncNowBtn = document.getElementById("syncNowBtn");
const resetBtn = document.getElementById("resetBtn");

const kpiTotal = document.getElementById("kpiTotal");
const kpiLocked = document.getElementById("kpiLocked");
const kpiFlagged = document.getElementById("kpiFlagged");
const kpiValue = document.getElementById("kpiValue");

const pattiModal = document.getElementById("pattiModal");
const pattiContent = document.getElementById("pattiContent");
const whatsappLink = document.getElementById("whatsappLink");
const tallyLink = document.getElementById("tallyLink");
const closeModal = document.getElementById("closeModal");
const printPattiBtn = document.getElementById("printPattiBtn");

const newLotBtn = document.getElementById("newLotBtn");
const newLotModal = document.getElementById("newLotModal");
const closeNewLotModal = document.getElementById("closeNewLotModal");
const newLotForm = document.getElementById("newLotForm");

const editLotModal = document.getElementById("editLotModal");
const closeEditLotModal = document.getElementById("closeEditLotModal");
const editLotForm = document.getElementById("editLotForm");
const lotSearchInput = document.getElementById("lotSearchInput");
const lotStateFilter = document.getElementById("lotStateFilter");
const syntaxToggleBtn = document.getElementById("syntaxToggleBtn");
const syntaxPopover = document.getElementById("syntaxPopover");

const splitLotModal = document.getElementById("splitLotModal");
const closeSplitLotModal = document.getElementById("closeSplitLotModal");
const splitLotForm = document.getElementById("splitLotForm");

const pinUnlockModal = document.getElementById("pinUnlockModal");
const closePinModal = document.getElementById("closePinModal");
const pinUnlockForm = document.getElementById("pinUnlockForm");
const pinErrorMsg = document.getElementById("pinErrorMsg");

const workspaceModal = document.getElementById("workspaceModal");
const closeWorkspaceModal = document.getElementById("closeWorkspaceModal");
const workspaceChips = document.getElementById("workspaceChips");
const workspaceForm = document.getElementById("workspaceForm");

const settingsForm = document.getElementById("settingsForm");
const registryForm = document.getElementById("registryForm");
const regType = document.getElementById("regType");
const refreshAuditBtn = document.getElementById("refreshAuditBtn");

let simulatedOffline = false;
let offlineQueue = JSON.parse(localStorage.getItem("boliledger_queue") || "[]");
let offlineAudioCount = 0;

const I18N = {
  en: {
    tab_ledger: "Auction & Weighment",
    tab_registry: "Registry & Rates",
    tab_reports: "Reports & Audit",
    kpi_active: "Active Lots",
    kpi_locked: "Auction / Weighed",
    kpi_flagged: "Needs Review",
    kpi_settled: "Settled Payable",
    heard: "Transcript:",
    lots_heading: "Mandi Lots",
    lots_hint: "Voice-captured bids, weighments, and deterministic APMC settlement",
    new_lot: "New Lot",
    ptt_idle: "Speak",
    ptt_rec: "Stop",
    placeholder: "Type or dictate a command (e.g. Lot number, crop, rate, buyer)...",
  },
  hi: {
    tab_ledger: "लाइव बोली और तुलाई",
    tab_registry: "मंडी रजिस्ट्री और दरें",
    tab_reports: "रिपोर्ट और ऑडिट",
    kpi_active: "कुल लॉट",
    kpi_locked: "बोली लॉक",
    kpi_flagged: "सुरक्षा जांच",
    kpi_settled: "निपटान राशि",
    heard: "सुना गया:",
    lots_heading: "मंडी लॉट",
    lots_hint: "दो-चरण वॉइस खाता • 0% मूक त्रुटि",
    new_lot: "नया लॉट",
    ptt_idle: "बोलें",
    ptt_rec: "रुकें",
    placeholder: "हिंदी / हिंग्लिश में बोलें या टाइप करें...",
  },
  ta: {
    tab_ledger: "நேரடி ஏலம் & எடை",
    tab_registry: "மண்டி பதிவேடு & கட்டணம்",
    tab_reports: "அறிக்கை & தணிக்கை",
    kpi_active: "மொத்த லாட்கள்",
    kpi_locked: "ஏலம் உறுதி",
    kpi_flagged: "விலை எச்சரிக்கை",
    kpi_settled: "மொத்த தீர்வு",
    heard: "கேட்டது:",
    lots_heading: "மண்டி லாட்கள்",
    lots_hint: "இரு-நிலை குரல் கணக்கு • பிழையற்ற பாதுகாப்பு",
    new_lot: "புதிய லாட்",
    ptt_idle: "பேசு",
    ptt_rec: "நிறுத்து",
    placeholder: "தமிழ் / தங்கிலீஷில் பேசவும் அல்லது தட்டச்சு செய்யவும்...",
  },
  mr: {
    tab_ledger: "थेट लिलाव आणि तोलाई",
    tab_registry: "मंडी नोंदणी आणि दर",
    tab_reports: "अहवाल आणि ऑडिट",
    kpi_active: "एकूण लॉट",
    kpi_locked: "लिलाव पक्का",
    kpi_flagged: "दर तपासणी",
    kpi_settled: "एकूण रक्कम",
    heard: "ऐकले:",
    lots_heading: "मंडी लॉट",
    lots_hint: "दोन-टप्पे आवाज खाते • ०% मूक चूक",
    new_lot: "नवीन लॉट",
    ptt_idle: "बोला",
    ptt_rec: "थांबा",
    placeholder: "मराठीत बोला किंवा टाइप करा...",
  },
};

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function getWorkspaceToken(mandiId = currentMandiId) {
  return localStorage.getItem(`boliledger_token_${mandiId}`) || "";
}

function setWorkspaceToken(mandiId, token) {
  if (token) localStorage.setItem(`boliledger_token_${mandiId}`, token);
  else localStorage.removeItem(`boliledger_token_${mandiId}`);
}

function apiUrl(path, includeToken = false) {
  const sep = path.includes("?") ? "&" : "?";
  let url = `${path}${sep}mandi_id=${encodeURIComponent(currentMandiId)}`;
  if (includeToken) {
    const tok = getWorkspaceToken();
    if (tok) url += `&token=${encodeURIComponent(tok)}`;
  }
  return url;
}

async function apiFetch(path, options = {}) {
  const headers = new Headers(options.headers || {});
  const tok = getWorkspaceToken();
  if (tok) headers.set("X-Mandi-Token", tok);
  const res = await fetch(apiUrl(path), { ...options, headers });
  if (res.status === 401) {
    document.getElementById("pinTargetMandi").textContent = currentMandiId;
    pinErrorMsg.classList.add("hidden");
    pinUnlockModal.classList.remove("hidden");
    throw new Error("Workspace PIN required");
  }
  return res;
}

function applyLanguageUI() {
  const code = langSelect.value.startsWith("ta")
    ? "ta"
    : langSelect.value.startsWith("mr")
      ? "mr"
      : langSelect.value.startsWith("hi")
        ? "hi"
        : "en";
  const dict = I18N[code];
  document.querySelectorAll("[data-i18n]").forEach((el) => {
    const key = el.getAttribute("data-i18n");
    if (dict[key]) el.textContent = dict[key];
  });
  document.querySelector("#tabLedgerLabel span").textContent = dict.tab_ledger;
  document.querySelector("#tabRegistryLabel span").textContent = dict.tab_registry;
  document.querySelector("#tabReportsLabel span").textContent = dict.tab_reports;
  manualVoiceInput.placeholder = dict.placeholder;
  if (!isListening) pttLabel.textContent = dict.ptt_idle;
}

async function speakText(text, lang = "hi-IN") {
  if (!text) return;
  if (appState.sarvam_enabled && !simulatedOffline) {
    try {
      const r = await fetch("/api/tts", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text, lang }),
      });
      if (r.ok) {
        const d = await r.json();
        if (d.audio_base64) {
          const audio = new Audio(`data:audio/wav;base64,${d.audio_base64}`);
          audio.play().catch(() => {});
          return;
        }
      }
    } catch (_) {}
  }
  if (!("speechSynthesis" in window)) return;
  window.speechSynthesis.cancel();
  const utter = new SpeechSynthesisUtterance(text);
  utter.lang = lang || "hi-IN";
  utter.rate = 1.05;
  window.speechSynthesis.speak(utter);
}

function showMicNote(msg) {
  if (!msg) {
    micStatusNote.classList.add("hidden");
    return;
  }
  micStatusNote.textContent = msg;
  micStatusNote.classList.remove("hidden");
}

// =========================================================================
// IndexedDB Offline Audio Queue (stores real 16kHz WAV Blobs when offline)
// =========================================================================
function openAudioDB() {
  return new Promise((resolve, reject) => {
    if (!("indexedDB" in window)) return reject(new Error("No IndexedDB"));
    const req = indexedDB.open("boliledger_audio_db", 1);
    req.onupgradeneeded = () => {
      const db = req.result;
      if (!db.objectStoreNames.contains("offline_audio")) {
        db.createObjectStore("offline_audio", { keyPath: "id", autoIncrement: true });
      }
    };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}

async function saveOfflineAudio(blob, lang, mandiId) {
  const db = await openAudioDB();
  return new Promise((resolve, reject) => {
    const tx = db.transaction("offline_audio", "readwrite");
    tx.objectStore("offline_audio").add({ blob, lang, mandiId, queued_at: new Date().toISOString() });
    tx.oncomplete = () => { db.close(); resolve(); };
    tx.onerror = () => { db.close(); reject(tx.error); };
  });
}

async function listOfflineAudio() {
  try {
    const db = await openAudioDB();
    return await new Promise((resolve) => {
      const tx = db.transaction("offline_audio", "readonly");
      const req = tx.objectStore("offline_audio").getAll();
      req.onsuccess = () => { db.close(); resolve(req.result || []); };
      req.onerror = () => { db.close(); resolve([]); };
    });
  } catch {
    return [];
  }
}

async function clearOfflineAudio() {
  try {
    const db = await openAudioDB();
    await new Promise((resolve) => {
      const tx = db.transaction("offline_audio", "readwrite");
      tx.objectStore("offline_audio").clear();
      tx.oncomplete = () => { db.close(); resolve(); };
      tx.onerror = () => { db.close(); resolve(); };
    });
  } catch {}
}

async function updateOfflineUI() {
  const audioItems = await listOfflineAudio();
  offlineAudioCount = audioItems.length;
  const totalQueued = offlineQueue.length + offlineAudioCount;
  const offlineLabel = document.getElementById("offlineToggleLabel");
  if (simulatedOffline) {
    if (offlineLabel) offlineLabel.textContent = "Offline";
    offlineToggle.className = "status-pill offline";
  } else {
    if (offlineLabel) offlineLabel.textContent = "Online";
    offlineToggle.className = "status-pill online";
  }
  queueCount.textContent = totalQueued;
  offlineQueueBar.classList.toggle("hidden", totalQueued === 0);
}

async function fetchWorkspace() {
  const res = await fetch(apiUrl("/api/workspace"), {
    headers: getWorkspaceToken() ? { "X-Mandi-Token": getWorkspaceToken() } : {},
  });
  appState = await res.json();
  currentMandiId = appState.mandi_id || currentMandiId;
  localStorage.setItem("boliledger_mandi", currentMandiId);

  const dbLabel = appState.db_backend === "postgres" ? "Supabase Postgres" : "Local SQLite";
  const aiLabel = appState.wispr_enabled
    ? "Wispr + Gemini AI"
    : appState.gemini_enabled
      ? "Gemini AI"
      : "Local NLP (Cloud Key Not Set)";
  const display = (appState.settings && appState.settings.display_name) || currentMandiId;
  const pinBadge = appState.settings && appState.settings.has_pin ? " (PIN)" : "";
  headerSubtitle.textContent = `${display} · ${dbLabel} · ${aiLabel}`;
  const wsLbl = document.getElementById("workspaceLabel");
  if (wsLbl) wsLbl.textContent = `${currentMandiId}${pinBadge}`;
  document.getElementById("dbBackendBadge").textContent = `${dbLabel} · ${aiLabel}`;
  if (resetBtn) resetBtn.classList.toggle("hidden", currentMandiId !== "default");

  if (appState.locked) {
    document.getElementById("pinTargetMandi").textContent = currentMandiId;
    pinErrorMsg.classList.add("hidden");
    pinUnlockModal.classList.remove("hidden");
    renderLots([]);
    updateKPIs([]);
    return;
  }

  renderLots(appState.lots || []);
  updateKPIs(appState.lots || []);
  renderRegistry(appState.registry || { FARMER: [], BUYER: [], CROP: [] });
  fillSettingsForm(appState.settings || {});
  renderWorkspaceChips(appState.workspaces || []);
  document.getElementById("csvExportLink").href = apiUrl("/api/report/csv", true);
}

function updateKPIs(lots) {
  kpiTotal.textContent = lots.length;
  kpiLocked.textContent = lots.filter((l) => l.state === "AUCTION_LOCKED" || l.state === "TULAI_RECONCILED").length;
  kpiFlagged.textContent = lots.filter((l) => l.state === "REVIEW_FLAGGED").length;
  const totalSettled = lots.reduce((sum, l) => sum + ((l.settlement && l.settlement.net_farmer_payable) || 0), 0);
  kpiValue.textContent = "₹" + Math.round(totalSettled).toLocaleString("en-IN");
}

function renderLots(lots) {
  lotsGrid.innerHTML = "";
  const q = (lotSearchInput ? lotSearchInput.value : "").trim().toLowerCase();
  const stateFilter = lotStateFilter ? lotStateFilter.value : "ALL";
  const filtered = lots.filter((l) => {
    if (stateFilter !== "ALL" && l.state !== stateFilter) return false;
    if (!q) return true;
    return (
      String(l.lot_id).includes(q) ||
      (l.farmer_name || "").toLowerCase().includes(q) ||
      (l.crop_name || "").toLowerCase().includes(q) ||
      (l.buyer_name || "").toLowerCase().includes(q)
    );
  });

  if (filtered.length === 0) {
    const msg = lots.length === 0
      ? `No lots in <strong>${escapeHtml(currentMandiId)}</strong> yet. Click <strong>+ New Lot</strong> to record a gate entry, or add farmers and crops in <strong>Registry &amp; Rates</strong>.`
      : `No lots match the current filter.`;
    lotsGrid.innerHTML = `<div class="empty-state">${msg}</div>`;
    return;
  }

  filtered.forEach((lot) => {
    const card = document.createElement("div");
    card.className = `lot-card state-${lot.state}`;

    let anomalyHTML = "";
    if (lot.anomaly_flags && lot.anomaly_flags.length > 0) {
      anomalyHTML = lot.anomaly_flags
        .map((a) => {
          const hasSuggestion = a.suggested_value !== "" && a.suggested_value !== null && a.suggested_value !== undefined;
          const inputType = a.field === "buyer_name" ? "text" : "number";
          const inputList = a.field === "buyer_name" ? 'list="buyerOptions"' : "";
          const placeholder = a.field === "buyer_name" ? "Enter buyer name" : a.field === "rate_per_qtl" ? "Enter rate (₹/Qtl)" : "Enter weight (Qtl)";
          const confirmBtn = hasSuggestion
            ? `<button class="fix-btn" onclick="resolveAnomaly(${lot.lot_id}, '${escapeHtml(a.field)}', '${escapeHtml(a.suggested_value)}')">
                Confirm ${a.field === "rate_per_qtl" ? "₹" + escapeHtml(a.suggested_value) : escapeHtml(a.suggested_value)}
               </button>`
            : "";
          return `
            <div class="anomaly-box">
              <p>Review Required: ${escapeHtml(a.reason)}</p>
              <div class="inline-fix-row">
                ${confirmBtn}
                <input id="fix_${lot.lot_id}_${escapeHtml(a.field)}" class="inline-fix-input" type="${inputType}" step="0.01" ${inputList} placeholder="${placeholder}" />
                <button class="fix-btn" onclick="submitManualFix(${lot.lot_id}, '${escapeHtml(a.field)}')">Save</button>
              </div>
            </div>`;
        })
        .join("");
    }

    let settlementHTML = "";
    if (lot.settlement && lot.settlement.net_farmer_payable) {
      const s = lot.settlement;
      settlementHTML = `
        <div class="settlement-box">
          <div class="settlement-row"><span>Billable Weight</span><span>${s.billable_weight_qtl} Qtl (${(s.billable_weight_qtl * 100).toLocaleString("en-IN")} kg)</span></div>
          <div class="settlement-row"><span>Gross Crop Value (0% GST Exempt)</span><span>₹${s.gross_produce_value_exempt.toLocaleString("en-IN")}</span></div>
          <div class="settlement-row"><span>Loading &amp; Weighing Fees (Hamali + Tulai)</span><span>-₹${s.total_farmer_deductions.toLocaleString("en-IN")}</span></div>
          <div class="settlement-row total"><span>Net Farmer Payout (Kisan Patti)</span><span>₹${s.net_farmer_payable.toLocaleString("en-IN")}</span></div>
          <div class="settlement-row"><span>Total Buyer Invoice (incl. Market Fee, Commission &amp; GST)</span><strong>₹${s.net_buyer_receivable.toLocaleString("en-IN")}</strong></div>
        </div>`;
    }

    const stateLabels = {
      GATE_ENTRY: "1. Waiting for Bid",
      AUCTION_LOCKED: "2. Bid Locked · Needs Weight",
      REVIEW_FLAGGED: "Needs Price Check",
      TULAI_RECONCILED: "3. Weighed · Ready to Settle",
      FINALIZED: "4. Settled & Paid",
    };
    const friendlyState = stateLabels[lot.state] || lot.state.replace(/_/g, " ");

    const canSplit = lot.state !== "FINALIZED" && (lot.bags || 0) >= 2;
    const splitBtn = canSplit ? `<button class="btn-subtle" onclick="openSplitLot(${lot.lot_id}, ${lot.bags})">Split Lot</button>` : "";

    let actionsHTML = "";
    if (lot.state === "GATE_ENTRY") {
      actionsHTML = `<div class="card-actions">
        <button class="btn-primary" onclick="openEditLot(${lot.lot_id}, 'editBuyer')">Step 2: Record Auction Bid</button>
        ${splitBtn}
        <button class="btn-danger-subtle" onclick="deleteLot(${lot.lot_id})">Delete</button>
      </div>`;
    } else if (lot.state === "AUCTION_LOCKED") {
      actionsHTML = `<div class="card-actions">
        <button class="btn-primary" onclick="openEditLot(${lot.lot_id}, 'editWeight')">Step 3: Enter Weight</button>
        <button class="btn-subtle" onclick="openEditLot(${lot.lot_id})">Edit Bid</button>
        ${splitBtn}
      </div>`;
    } else if (lot.state === "TULAI_RECONCILED") {
      actionsHTML = `<div class="card-actions">
        <button class="btn-primary" onclick="finalizeLot(${lot.lot_id})">Step 4: Finalize &amp; Create Receipt</button>
        <button class="btn-subtle" onclick="openEditLot(${lot.lot_id})">Edit</button>
        ${splitBtn}
      </div>`;
    } else if (lot.state === "FINALIZED") {
      actionsHTML = `<div class="card-actions">
        <button class="btn-primary" onclick="openPatti(${lot.lot_id})">View &amp; Share Receipt</button>
        <a class="btn-secondary" href="${escapeHtml(apiUrl(`/api/lots/${lot.lot_id}/tally-xml`, true))}">Download Accounting XML</a>
      </div>`;
    } else {
      actionsHTML = `<div class="card-actions">
        <button class="btn-subtle" onclick="openEditLot(${lot.lot_id})">Edit Details</button>
        ${splitBtn}
      </div>`;
    }

    card.innerHTML = `
      <div class="lot-top">
        <span class="lot-title">Lot #${lot.lot_id} · ${escapeHtml(lot.crop_name)}</span>
        <span class="state-pill pill-${lot.state}">${escapeHtml(friendlyState)}</span>
      </div>
      <div class="lot-meta">
        <div class="meta-cell"><span class="meta-label">Farmer</span><span class="meta-val">${escapeHtml(lot.farmer_name)}</span></div>
        <div class="meta-cell"><span class="meta-label">Winning Buyer</span><span class="meta-val">${escapeHtml(lot.buyer_name || "Awaiting auction")}</span></div>
        <div class="meta-cell"><span class="meta-label">Bid Price</span><span class="meta-val">${lot.rate_per_qtl ? "₹" + lot.rate_per_qtl.toLocaleString("en-IN") + " / 100 kg" : "Not bid yet"}</span></div>
        <div class="meta-cell"><span class="meta-label">Weight &amp; Bags</span><span class="meta-val">${lot.net_weight_qtl ? lot.net_weight_qtl + " Qtl (" + lot.bags + " bags)" : lot.bags ? lot.bags + " bags (Not weighed)" : "Not weighed"}</span></div>
      </div>
      ${anomalyHTML}
      ${settlementHTML}
      ${actionsHTML}
    `;
    lotsGrid.appendChild(card);
  });
}

function renderRegistry(reg) {
  const renderList = (elId, countId, items, isCrop = false) => {
    const ul = document.getElementById(elId);
    document.getElementById(countId).textContent = items.length;
    ul.innerHTML = "";
    items.forEach((item) => {
      const li = document.createElement("li");
      const subParts = [item.hindi_name, item.tamil_name, item.phone].filter(Boolean);
      if (isCrop && item.modal_max > 0) subParts.push(`₹${item.modal_min}–₹${item.modal_max}`);
      li.innerHTML = `
        <div>
          <strong>${escapeHtml(item.canonical_name)}</strong>
          <span class="reg-sub">${escapeHtml(subParts.join(" • "))}</span>
        </div>
        <button class="del-mini" onclick="deleteRegistryItem(${item.id})">✕</button>
      `;
      ul.appendChild(li);
    });
  };
  renderList("listFarmers", "countFarmers", reg.FARMER || []);
  renderList("listBuyers", "countBuyers", reg.BUYER || []);
  renderList("listCrops", "countCrops", reg.CROP || [], true);

  document.getElementById("farmerOptions").innerHTML = (reg.FARMER || [])
    .map((f) => `<option value="${escapeHtml(f.canonical_name)}"></option>`).join("");
  document.getElementById("buyerOptions").innerHTML = (reg.BUYER || [])
    .map((b) => `<option value="${escapeHtml(b.canonical_name)}"></option>`).join("");
  document.getElementById("cropOptions").innerHTML = (reg.CROP || [])
    .map((c) => `<option value="${escapeHtml(c.canonical_name)}"></option>`).join("");
}

function fillSettingsForm(s) {
  document.getElementById("setDisplayName").value = s.display_name || currentMandiId;
  document.getElementById("setApmcPct").value = s.apmc_fee_pct ?? "";
  document.getElementById("setRdfPct").value = s.rdf_cess_pct ?? "";
  document.getElementById("setAadatPct").value = s.aadat_pct ?? "";
  document.getElementById("setHamali").value = s.hamali_per_bag ?? "";
  document.getElementById("setTulai").value = s.tulai_per_bag ?? "";
  document.getElementById("setGstAadat").checked = Boolean(s.apply_gst_on_aadat);
  document.getElementById("setPin").value = "";
  document.getElementById("clearPin").checked = false;
}

function renderWorkspaceChips(workspaces) {
  workspaceChips.innerHTML = "";
  workspaces.forEach((w) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = w.mandi_id === currentMandiId ? "chip success" : "chip";
    btn.textContent = `${w.display_name} (${w.mandi_id})${w.has_pin ? " · PIN" : ""}`;
    btn.onclick = async () => switchWorkspace(w.mandi_id);
    workspaceChips.appendChild(btn);
  });
}

async function fetchAuditAndReports() {
  if (appState.locked) return;
  try {
    const res = await apiFetch("/api/audit");
    const data = await res.json();
    const s = data.summary || {};
    document.getElementById("repLots").textContent = s.total_lots ?? 0;
    document.getElementById("repFinalized").textContent = s.finalized_lots ?? 0;
    document.getElementById("repApmc").textContent = "₹" + Math.round(s.total_apmc_rdf || 0).toLocaleString("en-IN");
    document.getElementById("repAadat").textContent = "₹" + Math.round(s.total_aadat_gst || 0).toLocaleString("en-IN");
    document.getElementById("csvExportLink").href = apiUrl("/api/report/csv", true);

    const ul = document.getElementById("auditList");
    ul.innerHTML = "";
    const events = data.events || [];
    if (events.length === 0) {
      ul.innerHTML = `<li><span class="reg-sub">No voice events recorded in this workspace yet.</span></li>`;
      return;
    }
    events.forEach((ev) => {
      const li = document.createElement("li");
      const ts = (ev.created_at || "").replace("T", " ").slice(0, 19);
      li.innerHTML = `
        <div class="audit-meta">
          <span class="badge">${escapeHtml(ev.stage)}</span>
          <span class="provider-tag">${escapeHtml(ev.provider || "local")}</span>
          <span>${ev.lot_id ? "Lot #" + ev.lot_id : "No Lot"}</span>
          <span>• ${escapeHtml(ts)}</span>
        </div>
        <div><strong>${escapeHtml(ev.raw_transcript)}</strong></div>
        <span class="reg-sub">Normalized: ${escapeHtml(ev.normalized_transcript)}</span>
      `;
      ul.appendChild(li);
    });
  } catch (_) {}
}

async function switchWorkspace(mandiId) {
  currentMandiId = mandiId || "default";
  localStorage.setItem("boliledger_mandi", currentMandiId);
  const url = new URL(window.location);
  url.searchParams.set("mandi", currentMandiId);
  window.history.replaceState({}, "", url);
  workspaceModal.classList.add("hidden");
  voiceBanner.classList.add("hidden");
  await fetchWorkspace();
}

function applyVoiceResponse(data, fallbackLang) {
  const feedbackText = data.tts_text || data.tts_hindi;
  voiceBanner.classList.remove("hidden");
  stageBadge.textContent = `STAGE: ${data.parsed.stage}`;
  providerBadge.textContent = data.parsed.provider || "local";
  confBadge.textContent = `Confidence: ${Math.round(data.parsed.overall_confidence * 100)}%`;
  rawTranscript.textContent = data.parsed.raw_transcript;
  ttsFeedback.textContent = feedbackText;
  speakText(feedbackText, data.tts_lang || fallbackLang);
}

async function sendTranscript(text, explicitLang = null) {
  if (!text || !text.trim()) return;
  const activeLang = explicitLang || langSelect.value;

  if (simulatedOffline || !navigator.onLine) {
    offlineQueue.push({ transcript: text, lang: activeLang, queued_at: new Date().toISOString() });
    localStorage.setItem("boliledger_queue", JSON.stringify(offlineQueue));
    await updateOfflineUI();
    voiceBanner.classList.remove("hidden");
    stageBadge.textContent = "OFFLINE QUEUED";
    providerBadge.textContent = "offline";
    confBadge.textContent = "Saved Locally";
    rawTranscript.textContent = text;
    const isTamil = activeLang.startsWith("ta") || /[\u0B80-\u0BFF]/.test(text);
    ttsFeedback.textContent = isTamil
      ? "இணையம் இல்லை. ஆடியோ உள்ளூரில் சேமிக்கப்பட்டது, 4G வந்ததும் ஒத்திசைக்கப்படும்."
      : "Internet nahi hai. Audio local save ho gaya, 4G aate hi sync hoga.";
    speakText(ttsFeedback.textContent, isTamil ? "ta-IN" : "hi-IN");
    return;
  }

  const res = await apiFetch("/api/voice/process", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ transcript: text, lang: activeLang, mandi_id: currentMandiId }),
  });
  const data = await res.json();
  applyVoiceResponse(data, activeLang);
  if (data.lot) {
    const idx = (appState.lots || []).findIndex((l) => l.lot_id === data.lot.lot_id);
    if (idx >= 0) appState.lots[idx] = data.lot;
    else appState.lots = [...(appState.lots || []), data.lot].sort((a, b) => a.lot_id - b.lot_id);
    renderLots(appState.lots);
    updateKPIs(appState.lots);
  }
  await fetchWorkspace();
}

window.resolveAnomaly = async function (lotId, field, value) {
  const activeLang = langSelect.value;
  const res = await apiFetch("/api/lots/resolve-anomaly", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ lot_id: lotId, field, value: String(value), lang: activeLang, mandi_id: currentMandiId }),
  });
  const data = await res.json();
  const feedbackText = data.tts_text || data.tts_hindi;
  ttsFeedback.textContent = feedbackText;
  speakText(feedbackText, data.tts_lang || activeLang);
  await fetchWorkspace();
};

window.submitManualFix = async function (lotId, field) {
  const inp = document.getElementById(`fix_${lotId}_${field}`);
  if (!inp || !inp.value.trim()) return;
  await window.resolveAnomaly(lotId, field, inp.value.trim());
};

window.finalizeLot = async function (lotId) {
  const activeLang = langSelect.value;
  const res = await apiFetch(`/api/lots/${lotId}/finalize?lang=${encodeURIComponent(activeLang)}`, { method: "POST" });
  const data = await res.json();
  const feedbackText = data.tts_text || data.tts_hindi;
  ttsFeedback.textContent = feedbackText;
  speakText(feedbackText, data.tts_lang || activeLang);
  await fetchWorkspace();
  showPattiModal(lotId, data.whatsapp_text);
};

window.openPatti = async function (lotId) {
  const activeLang = langSelect.value;
  const res = await apiFetch(`/api/lots/${lotId}/finalize?lang=${encodeURIComponent(activeLang)}`, { method: "POST" });
  const data = await res.json();
  showPattiModal(lotId, data.whatsapp_text);
};

window.deleteLot = async function (lotId) {
  await apiFetch(`/api/lots/${lotId}`, { method: "DELETE" });
  await fetchWorkspace();
};

window.deleteRegistryItem = async function (itemId) {
  await apiFetch(`/api/registry/${itemId}`, { method: "DELETE" });
  await fetchWorkspace();
};

window.openEditLot = function (lotId, focusFieldId = null) {
  const lot = (appState.lots || []).find((l) => l.lot_id === lotId);
  if (!lot) return;
  document.getElementById("editLotTitleNum").textContent = lot.lot_id;
  document.getElementById("editLotId").value = lot.lot_id;
  document.getElementById("editFarmer").value = lot.farmer_name || "";
  document.getElementById("editCrop").value = lot.crop_name || "";
  document.getElementById("editBuyer").value = lot.buyer_name || "";
  document.getElementById("editRate").value = lot.rate_per_qtl || 0;
  document.getElementById("editBags").value = lot.bags || 0;
  document.getElementById("editWeight").value = lot.net_weight_qtl || 0;
  document.getElementById("editCut").value = lot.deduction_kg || 0;
  editLotModal.classList.remove("hidden");
  if (focusFieldId) {
    const el = document.getElementById(focusFieldId);
    if (el) {
      el.focus();
      if (el.select) el.select();
    }
  }
};

window.openSplitLot = function (lotId, bags) {
  document.getElementById("splitLotTitleNum").textContent = lotId;
  document.getElementById("splitLotId").value = lotId;
  const sb = document.getElementById("splitBagsInput");
  sb.value = Math.max(1, Math.floor(bags / 2));
  sb.max = Math.max(1, bags - 1);
  document.getElementById("splitNewLotId").value = "";
  splitLotModal.classList.remove("hidden");
};

function showPattiModal(lotId, whatsappText) {
  const modalTitle = pattiModal.querySelector(".modal-head h3");
  if (modalTitle) {
    modalTitle.textContent = langSelect.value.startsWith("ta")
      ? "🧾 விவசாயி பட்டி (Vivasayi Patti)"
      : langSelect.value.startsWith("mr")
        ? "🧾 शेतकरी पट्टी (Shetkari Patti)"
        : "🧾 किसान पट्टी (Kisan Patti)";
  }
  pattiContent.textContent = whatsappText;
  whatsappLink.href = `https://wa.me/?text=${encodeURIComponent(whatsappText)}`;
  tallyLink.href = apiUrl(`/api/lots/${lotId}/tally-xml`, true);
  pattiModal.classList.remove("hidden");
}

// =========================================================================
// Universal Live Microphone: AudioWorklet 16kHz WAV + Offline IndexedDB Queue
// =========================================================================
const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
let recognition = null;
let isListening = false;
let finalBuffer = "";

let audioCtx = null;
let mediaStream = null;
let audioNode = null;
let recordedSamples = [];
let inputSampleRate = 16000;

function stopListeningUI() {
  isListening = false;
  pttBtn.classList.remove("listening");
  applyLanguageUI();
  liveTranscriptBar.classList.add("hidden");
}

function encodeWav16k(chunks, srcRate) {
  const totalLen = chunks.reduce((s, c) => s + c.length, 0);
  const merged = new Float32Array(totalLen);
  let offset = 0;
  for (const c of chunks) {
    merged.set(c, offset);
    offset += c.length;
  }
  const targetRate = 16000;
  let samples = merged;
  if (srcRate !== targetRate && srcRate > targetRate) {
    const ratio = srcRate / targetRate;
    const outLen = Math.floor(merged.length / ratio);
    samples = new Float32Array(outLen);
    for (let i = 0; i < outLen; i++) samples[i] = merged[Math.floor(i * ratio)];
  }
  const buffer = new ArrayBuffer(44 + samples.length * 2);
  const view = new DataView(buffer);
  const writeStr = (pos, str) => { for (let i = 0; i < str.length; i++) view.setUint8(pos + i, str.charCodeAt(i)); };
  writeStr(0, "RIFF");
  view.setUint32(4, 36 + samples.length * 2, true);
  writeStr(8, "WAVE");
  writeStr(12, "fmt ");
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true);
  view.setUint16(22, 1, true);
  view.setUint32(24, targetRate, true);
  view.setUint32(28, targetRate * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  writeStr(36, "data");
  view.setUint32(40, samples.length * 2, true);
  let idx = 44;
  for (let i = 0; i < samples.length; i++) {
    const s = Math.max(-1, Math.min(1, samples[i]));
    view.setInt16(idx, s < 0 ? s * 0x8000 : s * 0x7fff, true);
    idx += 2;
  }
  return new Blob([buffer], { type: "audio/wav" });
}

const WORKLET_CODE = `
class PcmRecorderProcessor extends AudioWorkletProcessor {
  process(inputs) {
    const input = inputs[0];
    if (input && input[0] && input[0].length > 0) {
      this.port.postMessage(new Float32Array(input[0]));
    }
    return true;
  }
}
registerProcessor('pcm-recorder', PcmRecorderProcessor);
`;

async function startWavRecording() {
  showMicNote("");
  try {
    mediaStream = await navigator.mediaDevices.getUserMedia({ audio: true });
  } catch (err) {
    showMicNote(`Microphone permission denied (${err.name}). Allow mic access in your browser, or use the text input.`);
    return;
  }
  const AudioContextCls = window.AudioContext || window.webkitAudioContext;
  audioCtx = new AudioContextCls();
  inputSampleRate = audioCtx.sampleRate || 44100;
  const source = audioCtx.createMediaStreamSource(mediaStream);
  recordedSamples = [];

  if (audioCtx.audioWorklet) {
    const blobUrl = URL.createObjectURL(new Blob([WORKLET_CODE], { type: "application/javascript" }));
    await audioCtx.audioWorklet.addModule(blobUrl);
    URL.revokeObjectURL(blobUrl);
    const workletNode = new AudioWorkletNode(audioCtx, "pcm-recorder");
    workletNode.port.onmessage = (e) => {
      if (isListening) recordedSamples.push(e.data);
    };
    source.connect(workletNode);
    workletNode.connect(audioCtx.destination);
    audioNode = workletNode;
  } else {
    const scriptNode = audioCtx.createScriptProcessor(4096, 1, 1);
    scriptNode.onaudioprocess = (e) => {
      if (isListening) recordedSamples.push(new Float32Array(e.inputBuffer.getChannelData(0)));
    };
    source.connect(scriptNode);
    scriptNode.connect(audioCtx.destination);
    audioNode = scriptNode;
  }

  isListening = true;
  pttBtn.classList.add("listening");
  const code = langSelect.value.startsWith("ta") ? "ta" : langSelect.value.startsWith("mr") ? "mr" : langSelect.value.startsWith("hi") ? "hi" : "en";
  pttLabel.textContent = I18N[code].ptt_rec;
  liveTranscriptBar.classList.remove("hidden");
  interimText.textContent = simulatedOffline
    ? "Recording offline 16kHz WAV... tap again to queue locally"
    : "Recording 16kHz WAV... tap button again to process";
}

async function uploadAudioBlob(wavBlob, lang) {
  const fd = new FormData();
  fd.append("file", wavBlob, "utterance.wav");
  fd.append("lang", lang);
  fd.append("mandi_id", currentMandiId);
  const res = await apiFetch("/api/voice/audio", { method: "POST", body: fd });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    showMicNote(err.detail || "Cloud audio processing failed; try typing or speaking shorter.");
    return false;
  }
  const data = await res.json();
  applyVoiceResponse(data, lang);
  return true;
}

async function stopWavRecording() {
  stopListeningUI();
  if (audioNode) {
    audioNode.disconnect();
    audioNode = null;
  }
  if (mediaStream) {
    mediaStream.getTracks().forEach((t) => t.stop());
    mediaStream = null;
  }
  if (audioCtx) {
    await audioCtx.close();
    audioCtx = null;
  }
  if (recordedSamples.length === 0) return;

  const wavBlob = encodeWav16k(recordedSamples, inputSampleRate);
  if (simulatedOffline || !navigator.onLine) {
    await saveOfflineAudio(wavBlob, langSelect.value, currentMandiId);
    await updateOfflineUI();
    voiceBanner.classList.remove("hidden");
    stageBadge.textContent = "OFFLINE AUDIO QUEUED";
    providerBadge.textContent = "indexeddb";
    confBadge.textContent = "Saved Locally";
    rawTranscript.textContent = `[16kHz WAV Audio • ${(wavBlob.size / 1024).toFixed(1)} KB]`;
    ttsFeedback.textContent = langSelect.value.startsWith("ta")
      ? "இணையம் இல்லை. குரல் பதிவு உள்ளூரில் சேமிக்கப்பட்டது."
      : "Internet nahi hai. Voice recording local save ho gayi, 4G aate hi sync hogi.";
    speakText(ttsFeedback.textContent, langSelect.value);
    return;
  }

  pttLabel.textContent = "PROCESSING AUDIO...";
  try {
    const ok = await uploadAudioBlob(wavBlob, langSelect.value);
    if (ok) await fetchWorkspace();
  } catch (_) {
    showMicNote("Network error uploading audio.");
  } finally {
    applyLanguageUI();
  }
}

async function startWebSpeechMic() {
  showMicNote("");
  if (!SpeechRecognition) {
    showMicNote("Live Speech API is not supported in this browser. Use the input box or enable Cloud AI keys.");
    return;
  }
  if (navigator.mediaDevices && navigator.mediaDevices.getUserMedia) {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      stream.getTracks().forEach((t) => t.stop());
    } catch (err) {
      showMicNote(`Microphone permission denied (${err.name}). Allow mic access in your browser.`);
      return;
    }
  }
  recognition = new SpeechRecognition();
  recognition.lang = langSelect.value;
  recognition.interimResults = true;
  recognition.continuous = false;
  recognition.maxAlternatives = 1;
  finalBuffer = "";

  recognition.onstart = () => {
    isListening = true;
    pttBtn.classList.add("listening");
    pttLabel.textContent = "LISTENING... TAP TO STOP";
    liveTranscriptBar.classList.remove("hidden");
    interimText.textContent = "Listening... speak now";
  };
  recognition.onresult = (event) => {
    let interim = "";
    for (let i = event.resultIndex; i < event.results.length; i++) {
      const t = event.results[i][0].transcript;
      if (event.results[i].isFinal) finalBuffer += t + " ";
      else interim += t;
    }
    const preview = (finalBuffer + interim).trim();
    interimText.textContent = preview || "Listening...";
    manualVoiceInput.value = preview;
  };
  recognition.onerror = (event) => {
    stopListeningUI();
    showMicNote(`Mic error: ${event.error}. You can also type or dictate into the input box above.`);
  };
  recognition.onend = () => {
    stopListeningUI();
    const spoken = finalBuffer.trim() || manualVoiceInput.value.trim();
    if (spoken) sendTranscript(spoken);
  };
  try {
    recognition.start();
  } catch (e) {
    stopListeningUI();
    showMicNote("Could not start microphone.");
  }
}

pttBtn.addEventListener("click", () => {
  const canRecordWav =
    (appState.gemini_enabled || appState.wispr_enabled) &&
    navigator.mediaDevices &&
    navigator.mediaDevices.getUserMedia &&
    (window.AudioContext || window.webkitAudioContext);

  if (canRecordWav) {
    if (isListening) stopWavRecording();
    else startWavRecording();
  } else {
    if (isListening && recognition) recognition.stop();
    else startWebSpeechMic();
  }
});

// =========================================================================
// Event Bindings
// =========================================================================
document.querySelectorAll(".tab-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
    document.querySelectorAll(".tab-panel").forEach((p) => p.classList.add("hidden"));
    btn.classList.add("active");
    document.getElementById(btn.dataset.tab).classList.remove("hidden");
    if (btn.dataset.tab === "reportsTab") fetchAuditAndReports();
  });
});

refreshAuditBtn.addEventListener("click", fetchAuditAndReports);
langSelect.addEventListener("change", applyLanguageUI);

sendTextBtn.addEventListener("click", () => {
  sendTranscript(manualVoiceInput.value);
  manualVoiceInput.value = "";
});

manualVoiceInput.addEventListener("keydown", (e) => {
  if (e.key === "Enter") {
    sendTranscript(manualVoiceInput.value);
    manualVoiceInput.value = "";
  }
});

const guideCard = document.getElementById("guideCard");
const toggleGuideBtn = document.getElementById("toggleGuideBtn");
if (guideCard && toggleGuideBtn) {
  if (localStorage.getItem("boliledger_hide_guide") === "1") {
    guideCard.classList.add("collapsed");
    toggleGuideBtn.textContent = "Show Guide";
  }
  toggleGuideBtn.addEventListener("click", () => {
    const collapsed = guideCard.classList.toggle("collapsed");
    toggleGuideBtn.textContent = collapsed ? "Show Guide" : "Hide Guide";
    localStorage.setItem("boliledger_hide_guide", collapsed ? "1" : "0");
  });
}

if (lotSearchInput) lotSearchInput.addEventListener("input", () => renderLots(appState.lots || []));
if (lotStateFilter) lotStateFilter.addEventListener("change", () => renderLots(appState.lots || []));
if (syntaxToggleBtn && syntaxPopover) {
  syntaxToggleBtn.addEventListener("click", () => syntaxPopover.classList.toggle("hidden"));
}

offlineToggle.addEventListener("click", async () => {
  simulatedOffline = !simulatedOffline;
  await updateOfflineUI();
});

syncNowBtn.addEventListener("click", async () => {
  simulatedOffline = false;
  const toSyncText = [...offlineQueue];
  offlineQueue = [];
  localStorage.setItem("boliledger_queue", "[]");
  const toSyncAudio = await listOfflineAudio();
  await clearOfflineAudio();
  await updateOfflineUI();

  for (const item of toSyncText) {
    await sendTranscript(item.transcript, item.lang || null);
  }
  for (const item of toSyncAudio) {
    await uploadAudioBlob(item.blob, item.lang || langSelect.value);
  }
  if (toSyncAudio.length > 0) await fetchWorkspace();
});

resetBtn.addEventListener("click", async () => {
  await apiFetch("/api/reset-demo", { method: "POST" });
  voiceBanner.classList.add("hidden");
  showMicNote("");
  await fetchWorkspace();
});

closeModal.addEventListener("click", () => pattiModal.classList.add("hidden"));
printPattiBtn.addEventListener("click", () => window.print());

newLotBtn.addEventListener("click", () => newLotModal.classList.remove("hidden"));
closeNewLotModal.addEventListener("click", () => newLotModal.classList.add("hidden"));
newLotForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const lotNum = document.getElementById("lotNumInput").value;
  const payload = {
    lot_id: lotNum ? parseInt(lotNum, 10) : null,
    farmer_name: document.getElementById("lotFarmerInput").value,
    crop_name: document.getElementById("lotCropInput").value,
    bags: parseInt(document.getElementById("lotBagsInput").value || "0", 10),
  };
  const res = await apiFetch("/api/lots", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    alert(err.detail || "Could not create lot");
    return;
  }
  newLotForm.reset();
  newLotModal.classList.add("hidden");
  await fetchWorkspace();
});

closeEditLotModal.addEventListener("click", () => editLotModal.classList.add("hidden"));
editLotForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const lotId = parseInt(document.getElementById("editLotId").value, 10);
  const payload = {
    farmer_name: document.getElementById("editFarmer").value,
    crop_name: document.getElementById("editCrop").value,
    buyer_name: document.getElementById("editBuyer").value,
    rate_per_qtl: parseFloat(document.getElementById("editRate").value || "0"),
    bags: parseInt(document.getElementById("editBags").value || "0", 10),
    net_weight_qtl: parseFloat(document.getElementById("editWeight").value || "0"),
    deduction_kg: parseFloat(document.getElementById("editCut").value || "0"),
  };
  await apiFetch(`/api/lots/${lotId}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  editLotModal.classList.add("hidden");
  await fetchWorkspace();
});

closeSplitLotModal.addEventListener("click", () => splitLotModal.classList.add("hidden"));
splitLotForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const lotId = parseInt(document.getElementById("splitLotId").value, 10);
  const splitBags = parseInt(document.getElementById("splitBagsInput").value, 10);
  const newLotIdRaw = document.getElementById("splitNewLotId").value;
  const res = await apiFetch(`/api/lots/${lotId}/split`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ split_bags: splitBags, new_lot_id: newLotIdRaw ? parseInt(newLotIdRaw, 10) : null }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    alert(err.detail || "Could not split lot");
    return;
  }
  splitLotModal.classList.add("hidden");
  await fetchWorkspace();
});

closePinModal.addEventListener("click", () => pinUnlockModal.classList.add("hidden"));
pinUnlockForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  pinErrorMsg.classList.add("hidden");
  const pin = document.getElementById("unlockPinInput").value;
  const res = await fetch("/api/workspace/unlock", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ mandi_id: currentMandiId, pin }),
  });
  if (!res.ok) {
    pinErrorMsg.textContent = "Incorrect PIN. Please try again.";
    pinErrorMsg.classList.remove("hidden");
    return;
  }
  const data = await res.json();
  setWorkspaceToken(currentMandiId, data.token);
  pinUnlockForm.reset();
  pinUnlockModal.classList.add("hidden");
  await fetchWorkspace();
});

workspaceBtn.addEventListener("click", () => workspaceModal.classList.remove("hidden"));
closeWorkspaceModal.addEventListener("click", () => workspaceModal.classList.add("hidden"));
workspaceForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const payload = {
    mandi_id: document.getElementById("wsIdInput").value,
    display_name: document.getElementById("wsNameInput").value || null,
    pin: document.getElementById("wsPinInput").value || null,
    load_sample: document.getElementById("wsSampleCheck").checked,
  };
  const res = await fetch("/api/workspace", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const data = await res.json();
  if (data.token) setWorkspaceToken(data.mandi_id, data.token);
  workspaceForm.reset();
  await switchWorkspace(data.mandi_id);
});

regType.addEventListener("change", () => {
  const isCrop = regType.value === "CROP";
  document.getElementById("modalMinWrap").classList.toggle("hidden", !isCrop);
  document.getElementById("modalMaxWrap").classList.toggle("hidden", !isCrop);
});

registryForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const rawAliases = document.getElementById("regAliases").value;
  const payload = {
    entity_type: regType.value,
    canonical_name: document.getElementById("regName").value,
    hindi_name: document.getElementById("regHindi").value,
    tamil_name: document.getElementById("regTamil").value,
    aliases: rawAliases ? rawAliases.split(",").map((s) => s.trim()).filter(Boolean) : [],
    phone: document.getElementById("regPhone").value,
    modal_min: parseFloat(document.getElementById("regModalMin").value || "0"),
    modal_max: parseFloat(document.getElementById("regModalMax").value || "0"),
  };
  await apiFetch("/api/registry", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  registryForm.reset();
  regType.dispatchEvent(new Event("change"));
  await fetchWorkspace();
});

settingsForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const payload = {
    display_name: document.getElementById("setDisplayName").value,
    apmc_fee_pct: parseFloat(document.getElementById("setApmcPct").value),
    rdf_cess_pct: parseFloat(document.getElementById("setRdfPct").value),
    aadat_pct: parseFloat(document.getElementById("setAadatPct").value),
    hamali_per_bag: parseFloat(document.getElementById("setHamali").value),
    tulai_per_bag: parseFloat(document.getElementById("setTulai").value),
    apply_gst_on_aadat: document.getElementById("setGstAadat").checked,
    pin: document.getElementById("setPin").value || null,
    clear_pin: document.getElementById("clearPin").checked,
  };
  const res = await apiFetch("/api/workspace/settings", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const data = await res.json();
  if (data.token !== null && data.token !== undefined) {
    setWorkspaceToken(currentMandiId, data.token);
  }
  await fetchWorkspace();
});

updateOfflineUI();
applyLanguageUI();
fetchWorkspace().then(() => {
  if (!hasExplicitMandi && !appState.locked) {
    workspaceModal.classList.remove("hidden");
  }
});
