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

function apiUrl(path, mandiId = currentMandiId) {
  const sep = path.includes("?") ? "&" : "?";
  return `${path}${sep}mandi_id=${encodeURIComponent(mandiId)}`;
}

class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.status = status;
  }
}

function errorDetail(body, fallback) {
  if (!body || !body.detail) return fallback;
  if (typeof body.detail === "string") return body.detail;
  if (Array.isArray(body.detail) && body.detail[0] && body.detail[0].msg) {
    const loc = (body.detail[0].loc || []).slice(-1)[0];
    return loc ? `${loc}: ${body.detail[0].msg}` : body.detail[0].msg;
  }
  return fallback;
}

// The workspace token travels only in a header, never in a URL.
async function apiFetch(path, options = {}, mandiId = currentMandiId) {
  const headers = new Headers(options.headers || {});
  const tok = getWorkspaceToken(mandiId);
  if (tok) headers.set("X-Mandi-Token", tok);
  const res = await fetch(apiUrl(path, mandiId), { ...options, headers });
  if (res.status === 401 && mandiId === currentMandiId) {
    document.getElementById("pinTargetMandi").textContent = currentMandiId;
    pinErrorMsg.classList.add("hidden");
    openModal(pinUnlockModal);
    throw new ApiError("Workspace PIN required", 401);
  }
  return res;
}

// apiFetch + JSON body + uniform error handling. Throws ApiError with the server's message.
async function apiJson(path, options = {}, mandiId = currentMandiId) {
  const res = await apiFetch(path, options, mandiId);
  const body = await res.json().catch(() => null);
  if (!res.ok) throw new ApiError(errorDetail(body, `Request failed (${res.status})`), res.status);
  return body;
}

const noticeBar = document.getElementById("noticeBar");
let noticeTimer = null;
function showNotice(message, kind = "error") {
  if (!noticeBar) return;
  noticeBar.textContent = message;
  noticeBar.className = `notice notice-${kind}`;
  clearTimeout(noticeTimer);
  noticeTimer = setTimeout(() => noticeBar.classList.add("hidden"), kind === "error" ? 8000 : 4000);
}

function reportError(err) {
  if (err && err.status === 401) return; // PIN dialog already shown
  const offline = err instanceof TypeError; // fetch() network failure
  showNotice(offline ? "Server not reachable. Check the connection and try again." : (err && err.message) || "Something went wrong.");
}

// Disable a control while its request runs, so a double tap cannot submit twice.
async function withBusy(el, fn) {
  if (el && el.disabled) return;
  if (el) { el.disabled = true; el.setAttribute("aria-busy", "true"); }
  try {
    return await fn();
  } catch (err) {
    reportError(err);
  } finally {
    if (el) { el.disabled = false; el.removeAttribute("aria-busy"); }
  }
}

function formatINR(value) {
  return "₹" + Number(value || 0).toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

async function downloadFile(path, fallbackName) {
  const res = await apiFetch(path);
  if (!res.ok) {
    const body = await res.json().catch(() => null);
    throw new ApiError(errorDetail(body, `Download failed (${res.status})`), res.status);
  }
  const blob = await res.blob();
  const match = /filename=([^;]+)/.exec(res.headers.get("Content-Disposition") || "");
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = match ? match[1].trim() : fallbackName;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}

let lastFocused = null;
function openModal(modal) {
  lastFocused = document.activeElement;
  modal.classList.remove("hidden");
  const first = modal.querySelector("input:not([type=hidden]), select, button:not(.close-btn), a[href]");
  if (first) first.focus();
}

function closeModalEl(modal) {
  modal.classList.add("hidden");
  if (lastFocused && lastFocused.focus) lastFocused.focus();
}

document.addEventListener("keydown", (e) => {
  if (e.key !== "Escape") return;
  const open = [...document.querySelectorAll(".modal:not(.hidden)")].pop();
  if (open) closeModalEl(open);
});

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
      const r = await apiFetch("/api/tts", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text, lang, mandi_id: currentMandiId }),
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

async function deleteOfflineAudio(id) {
  try {
    const db = await openAudioDB();
    await new Promise((resolve) => {
      const tx = db.transaction("offline_audio", "readwrite");
      tx.objectStore("offline_audio").delete(id);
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
  let res;
  try {
    res = await fetch(apiUrl("/api/workspace"), {
      headers: getWorkspaceToken() ? { "X-Mandi-Token": getWorkspaceToken() } : {},
    });
  } catch (err) {
    headerSubtitle.textContent = "Server not reachable";
    reportError(err);
    return;
  }
  if (res.status === 404 && currentMandiId !== "default") {
    showNotice(`Workspace "${currentMandiId}" was not found. Opened the demo workspace instead.`);
    currentMandiId = "default";
    localStorage.setItem("boliledger_mandi", currentMandiId);
    return fetchWorkspace();
  }
  if (!res.ok) {
    const body = await res.json().catch(() => null);
    headerSubtitle.textContent = "Could not load workspace";
    showNotice(errorDetail(body, `Could not load workspace (${res.status})`));
    return;
  }
  appState = await res.json();
  currentMandiId = appState.mandi_id || currentMandiId;
  localStorage.setItem("boliledger_mandi", currentMandiId);

  const dbLabel = appState.db_backend === "postgres" ? "Supabase Postgres" : "Local SQLite";
  // Say exactly which engines are active: Wispr transcribes, Gemini extracts, and the local
  // parser always validates (and extracts when Gemini is not configured).
  const engines = [];
  if (appState.wispr_enabled) engines.push("Wispr Flow speech-to-text");
  if (appState.gemini_enabled) engines.push("Gemini");
  const aiLabel = engines.length
    ? `${engines.join(" + ")}${appState.gemini_enabled ? "" : " + local parser"}`
    : "Local parser (no cloud speech key)";
  const display = (appState.settings && appState.settings.display_name) || currentMandiId;
  const pinBadge = appState.settings && appState.settings.has_pin ? " (PIN)" : "";
  headerSubtitle.textContent = `${display} · ${dbLabel} · ${aiLabel}`;
  const wsLbl = document.getElementById("workspaceLabel");
  if (wsLbl) wsLbl.textContent = `${currentMandiId}${pinBadge}`;
  document.getElementById("dbBackendBadge").textContent = `${dbLabel} · ${aiLabel}`;
  if (resetBtn) resetBtn.classList.toggle("hidden", currentMandiId !== "default");

  renderWorkspaceChips(appState.workspaces || []);
  if (appState.locked) {
    document.getElementById("pinTargetMandi").textContent = currentMandiId;
    pinErrorMsg.classList.add("hidden");
    openModal(pinUnlockModal);
    renderLots([]);
    updateKPIs([]);
    return;
  }

  renderLots(appState.lots || []);
  updateKPIs(appState.lots || []);
  renderRegistry(appState.registry || { FARMER: [], BUYER: [], CROP: [] });
  fillSettingsForm(appState.settings || {});
}

function updateKPIs(lots) {
  kpiTotal.textContent = lots.length;
  kpiLocked.textContent = lots.filter((l) => l.state === "AUCTION_LOCKED" || l.state === "TULAI_RECONCILED").length;
  kpiFlagged.textContent = lots.filter((l) => l.state === "REVIEW_FLAGGED").length;
  // Sum in paise to avoid floating-point drift across many lots.
  const paise = lots.reduce((sum, l) => sum + Math.round(((l.settlement && l.settlement.net_farmer_payable) || 0) * 100), 0);
  kpiValue.textContent = "₹" + Math.round(paise / 100).toLocaleString("en-IN");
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

    // No inline event handlers: values go into data-* attributes (HTML-escaped) and a single
    // delegated listener reads them, so a hostile buyer name cannot become JavaScript.
    const lotId = Number(lot.lot_id);
    let anomalyHTML = "";
    if (lot.anomaly_flags && lot.anomaly_flags.length > 0) {
      anomalyHTML = lot.anomaly_flags
        .map((a) => {
          const field = ["buyer_name", "rate_per_qtl", "net_weight_qtl"].includes(a.field) ? a.field : "";
          const hasSuggestion = a.suggested_value !== "" && a.suggested_value !== null && a.suggested_value !== undefined;
          const isBuyer = field === "buyer_name";
          const label = isBuyer ? "Buyer name" : field === "rate_per_qtl" ? "Rate (₹ per quintal)" : "Net weight (quintals)";
          const inputId = `fix_${lotId}_${field}`;
          const shown = field === "rate_per_qtl" ? formatINR(a.suggested_value) : String(a.suggested_value ?? "");
          const confirmBtn = hasSuggestion
            ? `<button type="button" class="fix-btn" data-action="resolve" data-lot="${lotId}" data-field="${field}" data-value="${escapeHtml(a.suggested_value)}">Confirm ${escapeHtml(shown)}</button>`
            : "";
          return `
            <div class="anomaly-box" role="alert">
              <p>Review required: ${escapeHtml(a.reason)}</p>
              <div class="inline-fix-row">
                ${confirmBtn}
                <label class="visually-hidden" for="${inputId}">${label}</label>
                <input id="${inputId}" class="inline-fix-input" type="${isBuyer ? "text" : "number"}" ${isBuyer ? 'list="buyerOptions"' : 'step="0.01" min="0" inputmode="decimal"'} placeholder="${isBuyer ? "Enter buyer name" : field === "rate_per_qtl" ? "Enter rate (₹/Qtl)" : "Enter weight (Qtl)"}" />
                <button type="button" class="fix-btn" data-action="fix" data-lot="${lotId}" data-field="${field}">Save</button>
              </div>
            </div>`;
        })
        .join("");
    }

    let settlementHTML = "";
    const s = lot.settlement || {};
    if (Object.keys(s).length > 0) {
      settlementHTML = `
        <div class="settlement-box">
          <div class="settlement-row"><span>Billable Weight</span><span>${Number(s.billable_weight_qtl)} Qtl (${(Number(s.billable_weight_qtl) * 100).toLocaleString("en-IN", { maximumFractionDigits: 1 })} kg)</span></div>
          <div class="settlement-row"><span>Gross Crop Value (0% GST Exempt)</span><span>${formatINR(s.gross_produce_value_exempt)}</span></div>
          <div class="settlement-row"><span>Loading &amp; Weighing Fees (Hamali + Tulai)</span><span>-${formatINR(s.total_farmer_deductions)}</span></div>
          <div class="settlement-row total"><span>Net Farmer Payout (Kisan Patti)</span><span>${formatINR(s.net_farmer_payable)}</span></div>
          <div class="settlement-row"><span>Total Buyer Invoice (incl. Market Fee, Commission &amp; GST)</span><strong>${formatINR(s.net_buyer_receivable)}</strong></div>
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

    const bags = Number(lot.bags || 0);
    // Splitting moves bags, not weight, so it is offered only before weighment.
    const canSplit = lot.state !== "FINALIZED" && bags >= 2 && !lot.net_weight_qtl;
    const splitBtn = canSplit ? `<button type="button" class="btn-subtle" data-action="split" data-lot="${lotId}" data-bags="${bags}">Split Lot</button>` : "";
    const btn = (cls, action, label, extra = "") => `<button type="button" class="${cls}" data-action="${action}" data-lot="${lotId}" ${extra}>${label}</button>`;

    let actionsHTML = "";
    if (lot.state === "GATE_ENTRY") {
      actionsHTML = `<div class="card-actions">
        ${btn("btn-primary", "edit", "Step 2: Record Auction Bid", 'data-focus="editBuyer"')}
        ${splitBtn}
        ${btn("btn-danger-subtle", "delete", "Delete")}
      </div>`;
    } else if (lot.state === "AUCTION_LOCKED") {
      actionsHTML = `<div class="card-actions">
        ${btn("btn-primary", "edit", "Step 3: Enter Weight", 'data-focus="editWeight"')}
        ${btn("btn-subtle", "edit", "Edit Bid")}
        ${splitBtn}
      </div>`;
    } else if (lot.state === "TULAI_RECONCILED") {
      actionsHTML = `<div class="card-actions">
        ${btn("btn-primary", "finalize", "Step 4: Finalize &amp; Create Receipt")}
        ${btn("btn-subtle", "edit", "Edit")}
      </div>`;
    } else if (lot.state === "FINALIZED") {
      actionsHTML = `<div class="card-actions">
        ${btn("btn-primary", "patti", "View &amp; Share Receipt")}
        ${btn("btn-secondary", "tally", "Download Accounting XML")}
      </div>`;
    } else {
      actionsHTML = `<div class="card-actions">
        ${btn("btn-subtle", "edit", "Edit Details")}
        ${splitBtn}
      </div>`;
    }

    const rate = Number(lot.rate_per_qtl || 0);
    const weight = Number(lot.net_weight_qtl || 0);
    card.innerHTML = `
      <div class="lot-top">
        <span class="lot-title">Lot #${lotId} · ${escapeHtml(lot.crop_name)}</span>
        <span class="state-pill pill-${escapeHtml(lot.state)}">${escapeHtml(friendlyState)}</span>
      </div>
      <div class="lot-meta">
        <div class="meta-cell"><span class="meta-label">Farmer</span><span class="meta-val">${escapeHtml(lot.farmer_name)}</span></div>
        <div class="meta-cell"><span class="meta-label">Winning Buyer</span><span class="meta-val">${escapeHtml(lot.buyer_name || "Awaiting auction")}</span></div>
        <div class="meta-cell"><span class="meta-label">Bid Price</span><span class="meta-val">${rate ? formatINR(rate) + " / 100 kg" : "Not bid yet"}</span></div>
        <div class="meta-cell"><span class="meta-label">Weight &amp; Bags</span><span class="meta-val">${weight ? `${weight} Qtl (${bags} bags)` : bags ? `${bags} bags (Not weighed)` : "Not weighed"}</span></div>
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
        <button type="button" class="del-mini" data-action="delete-registry" data-id="${Number(item.id)}" aria-label="Remove ${escapeHtml(item.canonical_name)}">✕</button>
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
    const data = await apiJson("/api/audit");
    const s = data.summary || {};
    document.getElementById("repLots").textContent = s.total_lots ?? 0;
    document.getElementById("repFinalized").textContent = s.finalized_lots ?? 0;
    document.getElementById("repApmc").textContent = formatINR(s.total_apmc_rdf);
    document.getElementById("repAadat").textContent = formatINR(s.total_aadat_gst);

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
          <span>${ev.lot_id ? "Lot #" + Number(ev.lot_id) : "No Lot"}</span>
          <span>• ${escapeHtml(ts)}</span>
        </div>
        <div><strong>${escapeHtml(ev.raw_transcript)}</strong></div>
        <span class="reg-sub">Normalized: ${escapeHtml(ev.normalized_transcript)}</span>
      `;
      ul.appendChild(li);
    });
  } catch (err) {
    reportError(err);
  }
}

async function switchWorkspace(mandiId) {
  currentMandiId = mandiId || "default";
  localStorage.setItem("boliledger_mandi", currentMandiId);
  const url = new URL(window.location);
  url.searchParams.set("mandi", currentMandiId);
  window.history.replaceState({}, "", url);
  closeModalEl(workspaceModal);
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

function saveTextQueue() {
  localStorage.setItem("boliledger_queue", JSON.stringify(offlineQueue));
}

function showQueuedBanner(text, isTamil) {
  voiceBanner.classList.remove("hidden");
  stageBadge.textContent = "OFFLINE QUEUED";
  providerBadge.textContent = "offline";
  confBadge.textContent = "Saved on this device";
  rawTranscript.textContent = text;
  ttsFeedback.textContent = isTamil
    ? "இணையம் இல்லை. உள்ளூரில் சேமிக்கப்பட்டது; இணைப்பு வந்ததும் 'Sync Now' அழுத்தவும்."
    : "Internet nahi hai. Entry is phone par save hai; network aane par 'Sync Now' dabayein.";
  speakText(ttsFeedback.textContent, isTamil ? "ta-IN" : "hi-IN");
}

// Sends one utterance to the given workspace. Throws on failure.
async function postTranscript(text, lang, mandiId) {
  return apiJson("/api/voice/process", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ transcript: text, lang, mandi_id: mandiId }),
  }, mandiId);
}

async function sendTranscript(text, explicitLang = null) {
  if (!text || !text.trim()) return;
  const activeLang = explicitLang || langSelect.value;
  const isTamil = activeLang.startsWith("ta") || /[஀-௿]/.test(text);

  const queue = async () => {
    // Each queued entry remembers its workspace, so switching mandi before syncing
    // can never apply it to the wrong ledger.
    offlineQueue.push({ transcript: text, lang: activeLang, mandiId: currentMandiId, queued_at: new Date().toISOString() });
    saveTextQueue();
    await updateOfflineUI();
    showQueuedBanner(text, isTamil);
  };

  if (simulatedOffline || !navigator.onLine) return queue();
  try {
    const data = await postTranscript(text, activeLang, currentMandiId);
    applyVoiceResponse(data, activeLang);
    await fetchWorkspace();
  } catch (err) {
    if (err instanceof TypeError) return queue(); // network dropped mid-request
    reportError(err);
  }
}

async function resolveAnomaly(lotId, field, value) {
  const activeLang = langSelect.value;
  const data = await apiJson("/api/lots/resolve-anomaly", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ lot_id: lotId, field, value: String(value), lang: activeLang, mandi_id: currentMandiId }),
  });
  ttsFeedback.textContent = data.tts_text || data.tts_hindi;
  speakText(ttsFeedback.textContent, data.tts_lang || activeLang);
  await fetchWorkspace();
}

async function finalizeLot(lotId) {
  const lot = (appState.lots || []).find((l) => l.lot_id === lotId);
  const payable = lot && lot.settlement ? formatINR(lot.settlement.net_farmer_payable) : "";
  if (!window.confirm(`Finalize Lot #${lotId}${payable ? ` with farmer payout ${payable}` : ""}? A finalized lot cannot be edited.`)) return;
  const activeLang = langSelect.value;
  const data = await apiJson(`/api/lots/${lotId}/finalize?lang=${encodeURIComponent(activeLang)}`, { method: "POST" });
  ttsFeedback.textContent = data.tts_text || data.tts_hindi;
  speakText(ttsFeedback.textContent, data.tts_lang || activeLang);
  await fetchWorkspace();
  showPattiModal(lotId, data.whatsapp_text);
}

// Read-only: shows the stored receipt, never recalculates a finalized lot.
async function openPatti(lotId) {
  const data = await apiJson(`/api/lots/${lotId}/patti?lang=${encodeURIComponent(langSelect.value)}`);
  showPattiModal(lotId, data.whatsapp_text);
}

async function deleteLot(lotId) {
  if (!window.confirm(`Delete Lot #${lotId}? This cannot be undone.`)) return;
  await apiJson(`/api/lots/${lotId}`, { method: "DELETE" });
  await fetchWorkspace();
}

async function deleteRegistryItem(itemId) {
  await apiJson(`/api/registry/${itemId}`, { method: "DELETE" });
  await fetchWorkspace();
}

function openEditLot(lotId, focusFieldId = null) {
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
  openModal(editLotModal);
  if (focusFieldId) {
    const el = document.getElementById(focusFieldId);
    if (el) {
      el.focus();
      if (el.select) el.select();
    }
  }
}

function openSplitLot(lotId, bags) {
  document.getElementById("splitLotTitleNum").textContent = lotId;
  document.getElementById("splitLotId").value = lotId;
  const sb = document.getElementById("splitBagsInput");
  sb.value = Math.max(1, Math.floor(bags / 2));
  sb.max = Math.max(1, bags - 1);
  document.getElementById("splitNewLotId").value = "";
  openModal(splitLotModal);
}

let pattiLotId = null;
function showPattiModal(lotId, whatsappText) {
  const modalTitle = pattiModal.querySelector(".modal-head h3");
  if (modalTitle) {
    modalTitle.textContent = langSelect.value.startsWith("ta")
      ? "விவசாயி பட்டி (Vivasayi Patti)"
      : langSelect.value.startsWith("mr")
        ? "शेतकरी पट्टी (Shetkari Patti)"
        : "किसान पट्टी (Kisan Patti)";
  }
  pattiLotId = lotId;
  pattiContent.textContent = whatsappText || "";
  whatsappLink.href = `https://wa.me/?text=${encodeURIComponent(whatsappText || "")}`;
  openModal(pattiModal);
}

// One delegated listener for every button rendered from data.
document.addEventListener("click", (e) => {
  const el = e.target.closest("[data-action]");
  if (!el) return;
  const lotId = Number(el.dataset.lot);
  const action = el.dataset.action;
  if (action === "edit") return openEditLot(lotId, el.dataset.focus || null);
  if (action === "split") return openSplitLot(lotId, Number(el.dataset.bags));
  withBusy(el, async () => {
    if (action === "resolve") return resolveAnomaly(lotId, el.dataset.field, el.dataset.value);
    if (action === "fix") {
      const inp = document.getElementById(`fix_${lotId}_${el.dataset.field}`);
      if (!inp || !inp.value.trim()) throw new ApiError("Enter a value first.", 0);
      return resolveAnomaly(lotId, el.dataset.field, inp.value.trim());
    }
    if (action === "finalize") return finalizeLot(lotId);
    if (action === "patti") return openPatti(lotId);
    if (action === "tally") return downloadFile(`/api/lots/${lotId}/tally-xml`, `BoliLedger_Lot_${lotId}_Tally.xml`);
    if (action === "delete") return deleteLot(lotId);
    if (action === "delete-registry") return deleteRegistryItem(Number(el.dataset.id));
  });
});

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
  // Wispr Flow and Gemini expect 16 kHz mono. Downsample by averaging each source window
  // (a simple low-pass, so 48 kHz input does not alias); upsample by linear interpolation.
  const targetRate = 16000;
  let samples = merged;
  if (srcRate && srcRate !== targetRate) {
    const ratio = srcRate / targetRate;
    const outLen = Math.floor(merged.length / ratio);
    samples = new Float32Array(outLen);
    for (let i = 0; i < outLen; i++) {
      const start = i * ratio;
      if (ratio > 1) {
        const end = Math.min(merged.length, Math.floor(start + ratio));
        let sum = 0;
        let n = 0;
        for (let j = Math.floor(start); j < end; j++) { sum += merged[j]; n++; }
        samples[i] = n ? sum / n : 0;
      } else {
        const j = Math.floor(start);
        const frac = start - j;
        samples[i] = merged[j] * (1 - frac) + (merged[j + 1] ?? merged[j]) * frac;
      }
    }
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

async function uploadAudioBlob(wavBlob, lang, mandiId = currentMandiId) {
  const fd = new FormData();
  fd.append("file", wavBlob, "utterance.wav");
  fd.append("lang", lang);
  fd.append("mandi_id", mandiId);
  const res = await apiFetch("/api/voice/audio", { method: "POST", body: fd }, mandiId);
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    // Cloud speech is down or overloaded: stop routing taps to it for this session.
    if (res.status === 503) cloudAudioRetryAt = Date.now() + 5 * 60 * 1000;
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
  pttBtn.disabled = true;
  try {
    const ok = await uploadAudioBlob(wavBlob, langSelect.value);
    if (ok) await fetchWorkspace();
  } catch (err) {
    if (err instanceof TypeError) {
      await saveOfflineAudio(wavBlob, langSelect.value, currentMandiId);
      await updateOfflineUI();
      showMicNote("Network dropped. The recording is saved on this device; press Sync Now when online.");
    } else if (err.status !== 401) {
      showMicNote(err.message || "Audio upload failed.");
    }
  } finally {
    pttBtn.disabled = false;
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
    const cloudConfigured = appState.gemini_enabled || appState.wispr_enabled;
    // These errors mean the browser recognizer itself is unusable (no service, language, or
    // network); later taps then record audio for the cloud provider when one is configured.
    if (["network", "service-not-allowed", "language-not-supported"].includes(event.error) && cloudConfigured) {
      browserSpeechUnavailable = true;
      showMicNote(`Browser speech recognition failed (${event.error}). Tap Speak again to record for cloud transcription, or type the command.`);
      return;
    }
    showMicNote(`Mic error: ${event.error}. You can also type the command.`);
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

let cloudAudioRetryAt = 0; // after a cloud failure, skip cloud recording for 5 minutes (server cools down too)
let browserSpeechUnavailable = false;
let activeMicMode = null; // "browser" | "cloud" while listening

// Mic strategy: the browser's own recognizer (Chrome/Edge) returns text in about a second, and
// text always has the local parser as a fallback, so it is used first. Recording audio for the
// cloud provider (Gemini/Wispr) is used when the browser has no recognizer or it has failed.
// Measured on 2026-11-30: Gemini audio took 30-40 s and then failed during a provider outage.
function chooseMicMode() {
  const canRecordWav =
    Date.now() >= cloudAudioRetryAt &&
    (appState.gemini_enabled || appState.wispr_enabled) &&
    navigator.mediaDevices &&
    navigator.mediaDevices.getUserMedia &&
    (window.AudioContext || window.webkitAudioContext);
  if ((simulatedOffline || !navigator.onLine) && canRecordWav) return "cloud";
  if (SpeechRecognition && !browserSpeechUnavailable) return "browser";
  return canRecordWav ? "cloud" : "browser";
}

pttBtn.addEventListener("click", () => {
  if (isListening) {
    if (activeMicMode === "cloud") stopWavRecording();
    else if (recognition) recognition.stop();
    activeMicMode = null;
    return;
  }
  activeMicMode = chooseMicMode();
  if (activeMicMode === "cloud") startWavRecording();
  else startWebSpeechMic();
});

document.addEventListener("keydown", (e) => {
  if (e.altKey && (e.key === "m" || e.key === "M")) {
    e.preventDefault();
    if (!pttBtn.disabled) pttBtn.click();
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
  const text = manualVoiceInput.value;
  manualVoiceInput.value = "";
  withBusy(sendTextBtn, () => sendTranscript(text));
});

manualVoiceInput.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !sendTextBtn.disabled) {
    e.preventDefault();
    sendTextBtn.click();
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
  syntaxToggleBtn.addEventListener("click", () => {
    const hidden = syntaxPopover.classList.toggle("hidden");
    syntaxToggleBtn.setAttribute("aria-expanded", String(!hidden));
  });
}

offlineToggle.addEventListener("click", async () => {
  simulatedOffline = !simulatedOffline;
  await updateOfflineUI();
});

// Replays queued entries in order. An entry is removed only after the server accepted it;
// if the network fails again, the rest stay queued for the next attempt.
syncNowBtn.addEventListener("click", () => withBusy(syncNowBtn, async () => {
  simulatedOffline = false;
  let synced = 0;
  while (offlineQueue.length > 0) {
    const item = offlineQueue[0];
    const mandiId = item.mandiId || currentMandiId;
    try {
      const data = await postTranscript(item.transcript, item.lang || langSelect.value, mandiId);
      if (mandiId === currentMandiId) applyVoiceResponse(data, item.lang);
    } catch (err) {
      if (err instanceof TypeError) {
        showNotice(`Synced ${synced}; still offline. ${offlineQueue.length} item(s) kept on this device.`);
        await updateOfflineUI();
        return;
      }
      // The server rejected it (e.g. PIN required for that mandi). Keep it out of the loop
      // but tell the operator instead of dropping it silently.
      showNotice(`Could not sync "${item.transcript}" to ${mandiId}: ${err.message}`);
    }
    offlineQueue.shift();
    saveTextQueue();
    synced += 1;
  }

  const audioItems = await listOfflineAudio();
  for (const item of audioItems) {
    try {
      const ok = await uploadAudioBlob(item.blob, item.lang || langSelect.value, item.mandiId || currentMandiId);
      if (ok) await deleteOfflineAudio(item.id);
    } catch (err) {
      if (err instanceof TypeError) break;
      showNotice(err.message);
    }
  }
  await updateOfflineUI();
  await fetchWorkspace();
  if (synced) showNotice(`Synced ${synced} queued entr${synced === 1 ? "y" : "ies"}.`, "success");
}));

resetBtn.addEventListener("click", () => withBusy(resetBtn, async () => {
  if (!window.confirm("Reset the demo workspace? Lots, registry and fees go back to the sample data; all demo entries are removed.")) return;
  await apiJson("/api/reset-demo", { method: "POST" });
  voiceBanner.classList.add("hidden");
  showMicNote("");
  await fetchWorkspace();
}));

closeModal.addEventListener("click", () => closeModalEl(pattiModal));
printPattiBtn.addEventListener("click", () => window.print());
tallyLink.addEventListener("click", (e) => {
  e.preventDefault();
  if (pattiLotId) withBusy(tallyLink, () => downloadFile(`/api/lots/${pattiLotId}/tally-xml`, `BoliLedger_Lot_${pattiLotId}_Tally.xml`));
});
document.getElementById("csvExportLink").addEventListener("click", (e) => {
  e.preventDefault();
  withBusy(e.currentTarget, () => downloadFile("/api/report/csv", `BoliLedger_${currentMandiId}_Daily_Report.csv`));
});

newLotBtn.addEventListener("click", () => openModal(newLotModal));
closeNewLotModal.addEventListener("click", () => closeModalEl(newLotModal));
newLotForm.addEventListener("submit", (e) => {
  e.preventDefault();
  const submit = newLotForm.querySelector("[type=submit]");
  withBusy(submit, async () => {
    const lotNum = document.getElementById("lotNumInput").value;
    await apiJson("/api/lots", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        lot_id: lotNum ? parseInt(lotNum, 10) : null,
        farmer_name: document.getElementById("lotFarmerInput").value.trim(),
        crop_name: document.getElementById("lotCropInput").value.trim(),
        bags: parseInt(document.getElementById("lotBagsInput").value || "0", 10),
      }),
    });
    newLotForm.reset();
    closeModalEl(newLotModal);
    await fetchWorkspace();
  });
});

closeEditLotModal.addEventListener("click", () => closeModalEl(editLotModal));
editLotForm.addEventListener("submit", (e) => {
  e.preventDefault();
  const submit = editLotForm.querySelector("[type=submit]");
  withBusy(submit, async () => {
    const lotId = parseInt(document.getElementById("editLotId").value, 10);
    const data = await apiJson(`/api/lots/${lotId}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        farmer_name: document.getElementById("editFarmer").value.trim(),
        crop_name: document.getElementById("editCrop").value.trim(),
        buyer_name: document.getElementById("editBuyer").value.trim(),
        rate_per_qtl: parseFloat(document.getElementById("editRate").value || "0"),
        bags: parseInt(document.getElementById("editBags").value || "0", 10),
        net_weight_qtl: parseFloat(document.getElementById("editWeight").value || "0"),
        deduction_kg: parseFloat(document.getElementById("editCut").value || "0"),
      }),
    });
    closeModalEl(editLotModal);
    await fetchWorkspace();
    if (data.lot && data.lot.state === "REVIEW_FLAGGED") {
      showNotice(`Lot #${lotId} saved, but the rate is outside today's range. Confirm it on the card.`, "warning");
    }
  });
});

closeSplitLotModal.addEventListener("click", () => closeModalEl(splitLotModal));
splitLotForm.addEventListener("submit", (e) => {
  e.preventDefault();
  const submit = splitLotForm.querySelector("[type=submit]");
  withBusy(submit, async () => {
    const lotId = parseInt(document.getElementById("splitLotId").value, 10);
    const newLotIdRaw = document.getElementById("splitNewLotId").value;
    await apiJson(`/api/lots/${lotId}/split`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        split_bags: parseInt(document.getElementById("splitBagsInput").value, 10),
        new_lot_id: newLotIdRaw ? parseInt(newLotIdRaw, 10) : null,
      }),
    });
    closeModalEl(splitLotModal);
    await fetchWorkspace();
  });
});

closePinModal.addEventListener("click", () => closeModalEl(pinUnlockModal));
pinUnlockForm.addEventListener("submit", (e) => {
  e.preventDefault();
  const submit = pinUnlockForm.querySelector("[type=submit]");
  withBusy(submit, async () => {
    pinErrorMsg.classList.add("hidden");
    const res = await fetch("/api/workspace/unlock", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ mandi_id: currentMandiId, pin: document.getElementById("unlockPinInput").value }),
    });
    if (!res.ok) {
      pinErrorMsg.textContent = res.status === 429 ? "Too many wrong attempts. Wait a few minutes and try again." : "Incorrect PIN. Please try again.";
      pinErrorMsg.classList.remove("hidden");
      return;
    }
    const data = await res.json();
    setWorkspaceToken(currentMandiId, data.token);
    pinUnlockForm.reset();
    closeModalEl(pinUnlockModal);
    await fetchWorkspace();
  });
});

workspaceBtn.addEventListener("click", () => openModal(workspaceModal));
closeWorkspaceModal.addEventListener("click", () => closeModalEl(workspaceModal));
workspaceForm.addEventListener("submit", (e) => {
  e.preventDefault();
  const submit = workspaceForm.querySelector("[type=submit]");
  withBusy(submit, async () => {
    const res = await fetch("/api/workspace", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        mandi_id: document.getElementById("wsIdInput").value,
        display_name: document.getElementById("wsNameInput").value || null,
        pin: document.getElementById("wsPinInput").value || null,
        load_sample: document.getElementById("wsSampleCheck").checked,
      }),
    });
    const data = await res.json().catch(() => null);
    if (!res.ok) throw new ApiError(errorDetail(data, "Could not open workspace"), res.status);
    if (data.token) setWorkspaceToken(data.mandi_id, data.token);
    workspaceForm.reset();
    await switchWorkspace(data.mandi_id);
  });
});

regType.addEventListener("change", () => {
  const isCrop = regType.value === "CROP";
  document.getElementById("modalMinWrap").classList.toggle("hidden", !isCrop);
  document.getElementById("modalMaxWrap").classList.toggle("hidden", !isCrop);
});

registryForm.addEventListener("submit", (e) => {
  e.preventDefault();
  const submit = registryForm.querySelector("[type=submit]");
  withBusy(submit, async () => {
    const rawAliases = document.getElementById("regAliases").value;
    await apiJson("/api/registry", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        entity_type: regType.value,
        canonical_name: document.getElementById("regName").value.trim(),
        hindi_name: document.getElementById("regHindi").value.trim(),
        tamil_name: document.getElementById("regTamil").value.trim(),
        aliases: rawAliases ? rawAliases.split(",").map((s) => s.trim()).filter(Boolean) : [],
        phone: document.getElementById("regPhone").value.trim(),
        modal_min: parseFloat(document.getElementById("regModalMin").value || "0"),
        modal_max: parseFloat(document.getElementById("regModalMax").value || "0"),
      }),
    });
    registryForm.reset();
    regType.dispatchEvent(new Event("change"));
    await fetchWorkspace();
    showNotice("Registry entry added.", "success");
  });
});

settingsForm.addEventListener("submit", (e) => {
  e.preventDefault();
  const submit = settingsForm.querySelector("[type=submit]");
  withBusy(submit, async () => {
    const data = await apiJson("/api/workspace/settings", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        display_name: document.getElementById("setDisplayName").value,
        apmc_fee_pct: parseFloat(document.getElementById("setApmcPct").value),
        rdf_cess_pct: parseFloat(document.getElementById("setRdfPct").value),
        aadat_pct: parseFloat(document.getElementById("setAadatPct").value),
        hamali_per_bag: parseFloat(document.getElementById("setHamali").value),
        tulai_per_bag: parseFloat(document.getElementById("setTulai").value),
        apply_gst_on_aadat: document.getElementById("setGstAadat").checked,
        pin: document.getElementById("setPin").value || null,
        clear_pin: document.getElementById("clearPin").checked,
      }),
    });
    if (data.token !== null && data.token !== undefined) setWorkspaceToken(currentMandiId, data.token);
    await fetchWorkspace();
    showNotice("Settings saved. They apply to lots settled from now on; finalized lots keep their figures.", "success");
  });
});

updateOfflineUI();
applyLanguageUI();
fetchWorkspace().then(() => {
  if (!hasExplicitMandi && !appState.locked) openModal(workspaceModal);
});
