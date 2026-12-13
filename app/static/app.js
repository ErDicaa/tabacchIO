/* tabacchIO Frontend Application */

const state = {
  map: null,
  baseLayers: {},
  currentBaseStyle: "streets",
  machineLayer: null,
  osmLayer: null,
  userMarker: null,
  userAccuracyCircle: null,
  machines: [],
  osmItems: [],
  filters: {
    accepts_card: false,
    accepts_contactless: false,
    working_only: false,
    h24: false,
    gives_change: false,
    has_iqos_terea: false,
    has_vape: false,
    has_rolling_tobacco: false,
  },
  selectedMachine: null,
  pickMode: false,
  searchTimer: null,
  moveTimer: null,
  miniMap: null,
  miniMarker: null,
};

const STATUS_META = {
  WORKING: {
    label: "Funzionante",
    badgeClass: "bg-emerald-100 text-emerald-800 border-emerald-200",
    dotClass: "bg-emerald-500",
  },
  POS_DOWN: {
    label: "POS fuori servizio (solo contanti)",
    badgeClass: "bg-amber-100 text-amber-800 border-amber-200",
    dotClass: "bg-amber-500",
  },
  OUT_OF_ORDER: {
    label: "Segnalata spenta / guasta",
    badgeClass: "bg-rose-100 text-rose-800 border-rose-200",
    dotClass: "bg-rose-500",
  },
  UNVERIFIED: {
    label: "Da verificare",
    badgeClass: "bg-slate-100 text-slate-700 border-slate-200",
    dotClass: "bg-slate-400",
  },
};

const REPORT_LABELS = {
  CONFIRM: "Confermata funzionante",
  WORKING: "Tornata funzionante",
  POS_DOWN: "Segnalato POS guasto",
  OUT_OF_ORDER: "Segnalata spenta/guasta",
  EDIT: "Scheda aggiornata",
};

function escapeHtml(str) {
  if (!str) return "";
  return String(str)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function formatRelativeTime(isoString) {
  if (!isoString) return "mai";
  const date = new Date(isoString);
  const diffSec = Math.max(0, Math.floor((Date.now() - date.getTime()) / 1000));
  if (diffSec < 60) return "pochi secondi fa";
  const mins = Math.floor(diffSec / 60);
  if (mins < 60) return `${mins} min fa`;
  const hours = Math.floor(mins / 60);
  if (hours < 24) return `${hours} ${hours === 1 ? "ora" : "ore"} fa`;
  const days = Math.floor(hours / 24);
  return `${days} ${days === 1 ? "giorno" : "giorni"} fa`;
}

function showToast(message, type = "success") {
  const container = document.getElementById("toastContainer");
  const el = document.createElement("div");
  const color =
    type === "error"
      ? "bg-rose-600 text-white"
      : type === "info"
        ? "bg-slate-900 text-white"
        : "bg-emerald-600 text-white";
  el.className = `${color} px-4 py-2.5 rounded-2xl shadow-xl text-xs font-bold pointer-events-auto animate-slide-up`;
  el.textContent = message;
  container.appendChild(el);
  setTimeout(() => {
    el.style.opacity = "0";
    el.style.transition = "opacity 0.25s ease";
    setTimeout(() => el.remove(), 260);
  }, 3200);
}

function createPinIcon(machine) {
  let cls = "pin-cash";
  let symbol = "€";
  if (machine.status === "OUT_OF_ORDER") {
    cls = "pin-out";
    symbol = "!";
  } else if (machine.status === "POS_DOWN") {
    cls = "pin-pos-down";
    symbol = "€";
  } else if (machine.status === "UNVERIFIED") {
    cls = machine.accepts_card ? "pin-card" : "pin-osm";
    symbol = machine.accepts_card ? "T" : "T";
  } else if (machine.accepts_card) {
    cls = "pin-card";
    symbol = "T";
  }

  return L.divIcon({
    className: "",
    html: `<div class="tabacchio-pin ${cls}"><span class="tabacchio-pin-inner">${symbol}</span></div>`,
    iconSize: [34, 34],
    iconAnchor: [17, 34],
  });
}

function createOsmIcon() {
  return L.divIcon({
    className: "",
    html: `<div class="tabacchio-pin pin-osm"><span class="tabacchio-pin-inner">+</span></div>`,
    iconSize: [26, 26],
    iconAnchor: [13, 26],
  });
}

function initMap() {
  // Default view: Roma centro (zoom stradale leggibile fin da subito)
  state.map = L.map("map", {
    zoomControl: false,
    center: [41.9028, 12.4964],
    zoom: 13,
  });

  L.control.zoom({ position: "bottomright" }).addTo(state.map);

  // Layer stradale dettagliato OpenStreetMap Standard (mostra chiaramente vie, piazze, civici e POI)
  const osmStreets = L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
    maxZoom: 19,
  });

  // Layer Satellite Esri + etichette strade sopra
  const satImagery = L.tileLayer(
    "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
    {
      attribution: "Tiles &copy; Esri",
      maxZoom: 19,
    }
  );
  const satLabels = L.tileLayer(
    "https://services.arcgisonline.com/ArcGIS/rest/services/Reference/World_Transportation/MapServer/tile/{z}/{y}/{x}",
    {
      maxZoom: 19,
      opacity: 0.9,
    }
  );

  state.baseLayers = {
    streets: osmStreets,
    satellite: L.layerGroup([satImagery, satLabels]),
  };

  state.baseLayers.streets.addTo(state.map);

  state.osmLayer = L.layerGroup().addTo(state.map);
  state.machineLayer = L.layerGroup().addTo(state.map);

  state.map.on("click", (e) => {
    if (state.pickMode) {
      finishPickOnMap(e.latlng.lat, e.latlng.lng);
    } else {
      closeDetailPanel();
    }
  });

  state.map.on("moveend", () => {
    clearTimeout(state.moveTimer);
    state.moveTimer = setTimeout(() => {
      fetchMachines();
      if (state.map.getZoom() >= 13) {
        loadOsmInCurrentView(true);
      }
    }, 650);
  });
}

function setMapStyle(style) {
  if (state.currentBaseStyle === style || !state.baseLayers[style]) return;
  state.map.removeLayer(state.baseLayers[state.currentBaseStyle]);
  state.baseLayers[style].addTo(state.map);
  state.currentBaseStyle = style;

  const streetsBtn = document.getElementById("mapStyleStreets");
  const satBtn = document.getElementById("mapStyleSatellite");
  if (style === "streets") {
    streetsBtn.className = "px-2.5 py-1 rounded-lg bg-slate-900 text-white transition";
    satBtn.className = "px-2.5 py-1 rounded-lg text-slate-600 hover:text-slate-900 transition";
  } else {
    satBtn.className = "px-2.5 py-1 rounded-lg bg-slate-900 text-white transition";
    streetsBtn.className = "px-2.5 py-1 rounded-lg text-slate-600 hover:text-slate-900 transition";
  }
}

async function fetchMachines() {
  const params = new URLSearchParams();
  if (state.map && state.map.getZoom() >= 11) {
    const b = state.map.getBounds();
    params.set("min_lat", b.getSouth().toFixed(5));
    params.set("max_lat", b.getNorth().toFixed(5));
    params.set("min_lng", b.getWest().toFixed(5));
    params.set("max_lng", b.getEast().toFixed(5));
  }
  if (state.filters.accepts_card) params.set("accepts_card", "true");
  if (state.filters.accepts_contactless) params.set("accepts_contactless", "true");
  if (state.filters.working_only) params.set("status", "WORKING");
  if (state.filters.h24) params.set("hours_mode", "H24");
  if (state.filters.gives_change) params.set("gives_change", "true");
  if (state.filters.has_iqos_terea) params.set("has_iqos_terea", "true");
  if (state.filters.has_vape) params.set("has_vape", "true");
  if (state.filters.has_rolling_tobacco) params.set("has_rolling_tobacco", "true");

  try {
    const res = await fetch(`/api/machines?${params.toString()}`);
    if (!res.ok) throw new Error("Errore caricamento macchinette");
    state.machines = await res.json();
    renderMachineMarkers();
  } catch (err) {
    showToast("Impossibile caricare le macchinette", "error");
  }
}

function renderMachineMarkers() {
  state.machineLayer.clearLayers();
  for (const m of state.machines) {
    const marker = L.marker([m.lat, m.lng], { icon: createPinIcon(m) });
    marker.on("click", (e) => {
      L.DomEvent.stopPropagation(e);
      openMachineDetail(m.id);
    });
    marker.addTo(state.machineLayer);
  }
}

async function loadOsmInCurrentView(silent = false) {
  const zoom = state.map.getZoom();
  if (zoom < 12) {
    if (!silent) {
      showToast("Avvicina un po' la mappa (zoom su una città o quartiere) per caricare i tabaccai OSM", "info");
    }
    return;
  }
  const btn = document.getElementById("loadOsmBtn");
  const label = document.getElementById("loadOsmLabel");
  btn.disabled = true;
  label.textContent = "Aggiorno tabaccai in zona...";

  const bounds = state.map.getBounds();
  const params = new URLSearchParams({
    min_lat: bounds.getSouth().toFixed(5),
    max_lat: bounds.getNorth().toFixed(5),
    min_lng: bounds.getWest().toFixed(5),
    max_lng: bounds.getEast().toFixed(5),
  });

  try {
    const res = await fetch(`/api/osm/nearby?${params.toString()}`);
    if (!res.ok) throw new Error();
    const items = await res.json();
    state.osmItems = items;
    renderOsmMarkers();
    if (!silent) {
      if (items.length === 0) {
        showToast("Tutti i tabaccai in questa zona sono già sulla mappa", "info");
      } else {
        showToast(`Caricati ${items.length} tabaccai reali in questa zona`, "success");
      }
    }
  } catch {
    if (!silent) {
      showToast("OpenStreetMap temporaneamente occupato, riprova tra poco", "error");
    }
  } finally {
    btn.disabled = false;
    label.textContent = "Aggiorna tabaccai in questa zona";
  }
}

function renderOsmMarkers() {
  state.osmLayer.clearLayers();
  for (const item of state.osmItems) {
    const marker = L.marker([item.lat, item.lng], { icon: createOsmIcon() });
    marker.on("click", (e) => {
      L.DomEvent.stopPropagation(e);
      openOsmDetail(item);
    });
    marker.addTo(state.osmLayer);
  }
}

function showDetailPanel() {
  const panel = document.getElementById("detailPanel");
  panel.classList.remove("translate-y-full", "sm:-translate-x-[120%]");
}

function closeDetailPanel() {
  const panel = document.getElementById("detailPanel");
  panel.classList.add("translate-y-full", "sm:-translate-x-[120%]");
  state.selectedMachine = null;
}

async function openMachineDetail(machineId) {
  try {
    const res = await fetch(`/api/machines/${machineId}`);
    if (!res.ok) throw new Error();
    const m = await res.json();
    state.selectedMachine = m;
    renderMachineDetail(m);
    showDetailPanel();
    state.map.panTo([m.lat, m.lng], { animate: true });
  } catch {
    showToast("Errore apertura scheda", "error");
  }
}

function renderMachineDetail(m) {
  const meta = STATUS_META[m.status] || STATUS_META.UNVERIFIED;
  const gmapsUrl = `https://www.google.com/maps/dir/?api=1&destination=${m.lat},${m.lng}`;
  const streetViewUrl = `https://www.google.com/maps/@?api=1&map_action=pano&viewpoint=${m.lat},${m.lng}`;
  const gmapsSearchUrl = `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(`${m.name} ${m.address}`)}`;

  const changeBadge =
    m.gives_change === true
      ? `<span class="px-2.5 py-1 rounded-lg bg-emerald-50 text-emerald-700 text-xs font-semibold">Dà il resto</span>`
      : m.gives_change === false
        ? `<span class="px-2.5 py-1 rounded-lg bg-rose-50 text-rose-700 text-xs font-semibold">Non dà resto</span>`
        : `<span class="px-2.5 py-1 rounded-lg bg-slate-100 text-slate-600 text-xs font-semibold">Resto non noto</span>`;

  const hoursLabel =
    m.hours_mode === "H24"
      ? "Attiva H24"
      : m.hours_mode === "AFTER_HOURS"
        ? "Solo a negozio chiuso"
        : "Orario non noto";

  const products = [
    m.has_cigarettes && "Sigarette",
    m.has_iqos_terea && "IQOS / TEREA / HEETS",
    m.has_vape && "Svapo / Usa e getta",
    m.has_rolling_tobacco && "Trinciato & Cartine",
    m.has_services && "Ricariche / Servizi",
  ].filter(Boolean);

  const reportsHtml = (m.reports || [])
    .slice(0, 4)
    .map(
      (r) => `
      <div class="flex items-start justify-between text-xs py-1.5 border-b border-slate-100 last:border-0">
        <div>
          <span class="font-semibold text-slate-700">${escapeHtml(REPORT_LABELS[r.report_type] || r.report_type)}</span>
          ${r.comment ? `<p class="text-slate-500 mt-0.5">${escapeHtml(r.comment)}</p>` : ""}
        </div>
        <span class="text-[11px] text-slate-400 shrink-0 ml-2">${formatRelativeTime(r.created_at)}</span>
      </div>`
    )
    .join("");

  document.getElementById("detailContent").innerHTML = `
    <div class="flex items-start justify-between gap-2">
      <div>
        <span class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full border text-xs font-bold ${meta.badgeClass}">
          <span class="w-2 h-2 rounded-full ${meta.dotClass}"></span>
          ${meta.label}
        </span>
        <h2 class="text-lg font-extrabold text-slate-900 mt-2 leading-snug">${escapeHtml(m.name)}</h2>
        <p class="text-xs text-slate-500 mt-0.5">${escapeHtml(m.address)}</p>
      </div>
      <button onclick="closeDetailPanel()" class="p-1.5 rounded-xl hover:bg-slate-100 text-slate-400 hover:text-slate-700">
        <i data-lucide="x" class="w-5 h-5"></i>
      </button>
    </div>

    <div class="mt-3 flex items-center gap-2 text-[11px] text-slate-500 bg-slate-50 rounded-xl px-3 py-2">
      <i data-lucide="shield-check" class="w-4 h-4 text-emerald-600 shrink-0"></i>
      <span>Verificata <strong>${formatRelativeTime(m.last_verified_at)}</strong> · <strong>${m.confirmations_count}</strong> ${m.confirmations_count === 1 ? "conferma" : "conferme"}</span>
    </div>

    <!-- Pagamenti -->
    <div class="mt-4">
      <div class="text-[11px] font-bold uppercase tracking-wider text-slate-400 mb-1.5">Pagamenti & Resto</div>
      <div class="flex flex-wrap gap-1.5">
        <span class="px-2.5 py-1 rounded-lg text-xs font-semibold ${m.accepts_card ? "bg-emerald-50 text-emerald-800" : "bg-slate-100 text-slate-400 line-through"}">
          Carta / Bancomat
        </span>
        <span class="px-2.5 py-1 rounded-lg text-xs font-semibold ${m.accepts_contactless ? "bg-emerald-50 text-emerald-800" : "bg-slate-100 text-slate-400 line-through"}">
          Contactless / NFC
        </span>
        <span class="px-2.5 py-1 rounded-lg text-xs font-semibold ${m.accepts_cash ? "bg-sky-50 text-sky-800" : "bg-slate-100 text-slate-400 line-through"}">
          Contanti
        </span>
        ${changeBadge}
      </div>
    </div>

    <!-- Orari e Documenti -->
    <div class="mt-4 grid grid-cols-2 gap-2">
      <div class="bg-slate-50 rounded-xl p-2.5">
        <div class="text-[10px] font-bold uppercase tracking-wider text-slate-400">Orario</div>
        <div class="text-xs font-bold text-slate-800 mt-0.5">${hoursLabel}</div>
      </div>
      <div class="bg-slate-50 rounded-xl p-2.5">
        <div class="text-[10px] font-bold uppercase tracking-wider text-slate-400">Lettore Età</div>
        <div class="text-xs font-bold text-slate-800 mt-0.5">
          ${[m.reads_health_card && "Tessera Sanitaria", m.reads_cie && "CIE"].filter(Boolean).join(" · ") || "Non indicato"}
        </div>
      </div>
    </div>

    <!-- Prodotti -->
    <div class="mt-4">
      <div class="text-[11px] font-bold uppercase tracking-wider text-slate-400 mb-1.5">Prodotti disponibili</div>
      <div class="flex flex-wrap gap-1.5">
        ${products.map((p) => `<span class="px-2.5 py-1 rounded-lg bg-slate-100 text-slate-700 text-xs font-semibold">${escapeHtml(p)}</span>`).join("") || `<span class="text-xs text-slate-400">Non specificati</span>`}
      </div>
    </div>

    ${
      m.opening_hours || m.phone || m.google_rating
        ? `<div class="mt-3 bg-slate-50 border border-slate-200/80 rounded-xl p-2.5 text-xs text-slate-700 space-y-1">
            ${m.opening_hours ? `<div><span class="font-bold text-slate-500">Orari negozio:</span> ${escapeHtml(m.opening_hours)}</div>` : ""}
            ${m.phone ? `<div><span class="font-bold text-slate-500">Telefono:</span> <a href="tel:${escapeHtml(m.phone)}" class="text-emerald-700 font-semibold underline">${escapeHtml(m.phone)}</a></div>` : ""}
            ${m.google_rating ? `<div><span class="font-bold text-slate-500">Valutazione Google:</span> ⭐ ${m.google_rating}</div>` : ""}
           </div>`
        : ""
    }

    ${
      m.notes
        ? `<div class="mt-4 bg-amber-50/70 border border-amber-200/70 rounded-xl p-3 text-xs text-amber-950">
            <span class="font-bold block mb-0.5">Note community:</span>
            ${escapeHtml(m.notes)}
           </div>`
        : ""
    }

    <!-- Azioni rapide stile Waze -->
    <div class="mt-5 pt-4 border-t border-slate-100">
      <div class="text-[11px] font-bold uppercase tracking-wider text-slate-400 mb-2">Aggiorna stato (1 tap)</div>
      <div class="grid grid-cols-2 gap-2">
        <button onclick="sendQuickReport('${m.id}', 'CONFIRM')" class="flex items-center justify-center gap-1.5 py-2.5 px-3 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-bold transition active:scale-95">
          <i data-lucide="thumbs-up" class="w-4 h-4"></i> Conferma OK
        </button>
        <a href="${gmapsUrl}" target="_blank" rel="noopener noreferrer" class="flex items-center justify-center gap-1.5 py-2.5 px-3 rounded-xl bg-slate-900 hover:bg-slate-800 text-white text-xs font-bold transition">
          <i data-lucide="navigation" class="w-4 h-4"></i> Google Maps
        </a>
        <button onclick="sendQuickReport('${m.id}', 'POS_DOWN')" class="py-2 px-3 rounded-xl bg-amber-100 hover:bg-amber-200 text-amber-900 text-xs font-bold transition">
          POS guasto
        </button>
        <button onclick="sendQuickReport('${m.id}', 'OUT_OF_ORDER')" class="py-2 px-3 rounded-xl bg-rose-100 hover:bg-rose-200 text-rose-900 text-xs font-bold transition">
          Spenta / Guasta
        </button>
      </div>
      ${
        m.status !== "WORKING"
          ? `<button onclick="sendQuickReport('${m.id}', 'WORKING')" class="mt-2 w-full py-2 px-3 rounded-xl bg-emerald-50 hover:bg-emerald-100 text-emerald-800 border border-emerald-200 text-xs font-bold transition">
              Segnala come tornata funzionante
             </button>`
          : ""
      }
      <button onclick="openEditModal()" class="mt-2 w-full py-2 px-3 rounded-xl border border-slate-200 hover:bg-slate-50 text-slate-700 text-xs font-semibold transition">
        Modifica dettagli e funzioni
      </button>
      <div class="mt-2 grid grid-cols-2 gap-2">
        <a href="${streetViewUrl}" target="_blank" rel="noopener noreferrer" class="flex items-center justify-center gap-1.5 py-2 px-3 rounded-xl bg-sky-600 hover:bg-sky-700 text-white text-xs font-bold transition">
          <i data-lucide="eye" class="w-3.5 h-3.5"></i> Street View
        </a>
        <a href="${gmapsSearchUrl}" target="_blank" rel="noopener noreferrer" class="flex items-center justify-center gap-1.5 py-2 px-3 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-700 text-xs font-semibold transition">
          <i data-lucide="external-link" class="w-3.5 h-3.5"></i> Recensioni
        </a>
      </div>
    </div>

    ${
      reportsHtml
        ? `<div class="mt-4 pt-3 border-t border-slate-100">
            <div class="text-[11px] font-bold uppercase tracking-wider text-slate-400 mb-1">Ultime verifiche</div>
            ${reportsHtml}
           </div>`
        : ""
    }
  `;

  lucide.createIcons();
}

function openOsmDetail(item) {
  state.selectedMachine = null;
  const gmapsUrl = `https://www.google.com/maps/dir/?api=1&destination=${item.lat},${item.lng}`;
  const streetViewUrl = `https://www.google.com/maps/@?api=1&map_action=pano&viewpoint=${item.lat},${item.lng}`;

  document.getElementById("detailContent").innerHTML = `
    <div class="flex items-start justify-between gap-2">
      <div>
        <span class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-slate-100 text-slate-700 border border-slate-200 text-xs font-bold">
          OpenStreetMap · Non ancora su tabacchIO
        </span>
        <h2 class="text-lg font-extrabold text-slate-900 mt-2 leading-snug">${escapeHtml(item.name)}</h2>
        <p class="text-xs text-slate-500 mt-0.5">${escapeHtml(item.address)}</p>
      </div>
      <button onclick="closeDetailPanel()" class="p-1.5 rounded-xl hover:bg-slate-100 text-slate-400 hover:text-slate-700">
        <i data-lucide="x" class="w-5 h-5"></i>
      </button>
    </div>

    <div class="mt-4 bg-slate-50 rounded-2xl p-3.5 text-xs text-slate-600 space-y-1">
      <p>Questa tabaccheria è presente su OpenStreetMap ma nessuno ha ancora segnalato su <strong>tabacchIO</strong> se ha una macchinetta attiva o se accetta la carta.</p>
      ${item.osm_opening_hours ? `<p class="text-slate-500">Orari OSM: <strong>${escapeHtml(item.osm_opening_hours)}</strong></p>` : ""}
    </div>

    <div class="mt-4 flex flex-col gap-2">
      <button id="claimOsmBtn" class="w-full py-3 rounded-2xl bg-emerald-600 hover:bg-emerald-700 text-white font-bold text-sm shadow-lg shadow-emerald-600/20 transition">
        Aggiungi macchinetta qui
      </button>
      <div class="grid grid-cols-2 gap-2">
        <a href="${streetViewUrl}" target="_blank" rel="noopener noreferrer" class="flex items-center justify-center gap-1.5 py-2.5 rounded-xl bg-sky-600 hover:bg-sky-700 text-white text-xs font-bold transition">
          <i data-lucide="eye" class="w-4 h-4"></i> Street View
        </a>
        <a href="${gmapsUrl}" target="_blank" rel="noopener noreferrer" class="flex items-center justify-center gap-1.5 py-2.5 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-800 text-xs font-bold transition">
          <i data-lucide="navigation" class="w-4 h-4"></i> Google Maps
        </a>
      </div>
    </div>
  `;

  document.getElementById("claimOsmBtn").addEventListener("click", () => {
    openCreateModalFromOsm(item);
  });

  showDetailPanel();
  lucide.createIcons();
}

async function sendQuickReport(machineId, reportType) {
  try {
    const res = await fetch(`/api/machines/${machineId}/report`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ report_type: reportType }),
    });
    const data = await res.json();
    if (!res.ok) {
      showToast(data.detail || "Impossibile inviare la segnalazione", "error");
      return;
    }
    state.selectedMachine = data;
    renderMachineDetail(data);
    await fetchMachines();
    showToast("Grazie! Stato aggiornato per tutta la community", "success");
  } catch {
    showToast("Errore di rete durante la segnalazione", "error");
  }
}

function resetForm() {
  const form = document.getElementById("machineForm");
  form.reset();
  document.getElementById("formMachineId").value = "";
  document.getElementById("formOsmId").value = "";
  document.getElementById("formLat").value = "";
  document.getElementById("formLng").value = "";
  document.getElementById("coordsLabel").textContent = "Non selezionata";
  document.getElementById("formCash").checked = true;
  document.getElementById("formHealthCard").checked = true;
  document.getElementById("formCigarettes").checked = true;
  document.getElementById("locationPickerRow").classList.remove("hidden");
}

function openCreateModal(lat = null, lng = null) {
  resetForm();
  document.getElementById("modalTitle").textContent = "Segnala una macchinetta";
  document.getElementById("modalSubtitle").textContent = "Inserisci la via e aggancia il pin alla strada";
  document.getElementById("submitMachineBtn").textContent = "Pubblica macchinetta";
  document.getElementById("formCity").value = "Roma";

  document.getElementById("machineModal").classList.remove("hidden");
  if (lat !== null && lng !== null) {
    setFormCoords(lat, lng, true);
  } else {
    const center = state.map.getCenter();
    setFormCoords(center.lat, center.lng, true);
  }
  lucide.createIcons();
}

function openCreateModalFromOsm(item) {
  resetForm();
  document.getElementById("modalTitle").textContent = "Mappa questa macchinetta";
  document.getElementById("modalSubtitle").textContent = "Dati precompilati da OpenStreetMap";
  document.getElementById("submitMachineBtn").textContent = "Salva su tabacchIO";

  document.getElementById("formOsmId").value = item.osm_id;
  document.getElementById("formName").value = item.name;
  document.getElementById("formAddress").value = item.address;
  document.getElementById("formCity").value = item.city || "Roma";

  if (item.osm_accepts_card) document.getElementById("formCard").checked = true;
  if (item.osm_accepts_contactless) document.getElementById("formContactless").checked = true;

  document.getElementById("machineModal").classList.remove("hidden");
  setFormCoords(item.lat, item.lng, true);
  lucide.createIcons();
}

function openEditModal() {
  const m = state.selectedMachine;
  if (!m) return;
  resetForm();
  document.getElementById("modalTitle").textContent = "Modifica scheda macchinetta";
  document.getElementById("modalSubtitle").textContent = m.name;
  document.getElementById("submitMachineBtn").textContent = "Salva modifiche";
  document.getElementById("locationPickerRow").classList.add("hidden");

  document.getElementById("formMachineId").value = m.id;
  document.getElementById("formName").value = m.name;
  document.getElementById("formAddress").value = m.address;
  document.getElementById("formCity").value = m.city || "";
  setFormCoords(m.lat, m.lng);

  const statusRadio = document.querySelector(`input[name="status"][value="${m.status}"]`);
  if (statusRadio) statusRadio.checked = true;

  document.getElementById("formCard").checked = !!m.accepts_card;
  document.getElementById("formContactless").checked = !!m.accepts_contactless;
  document.getElementById("formCash").checked = !!m.accepts_cash;
  document.getElementById("formGivesChange").value =
    m.gives_change === true ? "true" : m.gives_change === false ? "false" : "unknown";
  document.getElementById("formHoursMode").value = m.hours_mode || "UNKNOWN";
  document.getElementById("formHealthCard").checked = !!m.reads_health_card;
  document.getElementById("formCie").checked = !!m.reads_cie;
  document.getElementById("formCigarettes").checked = !!m.has_cigarettes;
  document.getElementById("formIqos").checked = !!m.has_iqos_terea;
  document.getElementById("formVape").checked = !!m.has_vape;
  document.getElementById("formRolling").checked = !!m.has_rolling_tobacco;
  document.getElementById("formServices").checked = !!m.has_services;
  document.getElementById("formNotes").value = m.notes || "";

  document.getElementById("machineModal").classList.remove("hidden");
}

function closeModal() {
  document.getElementById("machineModal").classList.add("hidden");
}

function updateMiniMap(lat, lng) {
  const svLink = document.getElementById("modalStreetViewLink");
  if (svLink) {
    svLink.href = `https://www.google.com/maps/@?api=1&map_action=pano&viewpoint=${Number(lat).toFixed(6)},${Number(lng).toFixed(6)}`;
  }

  const container = document.getElementById("miniMap");
  if (!container) return;

  if (!state.miniMap) {
    state.miniMap = L.map("miniMap", {
      zoomControl: false,
      attributionControl: false,
      center: [lat, lng],
      zoom: 18,
    });
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", { maxZoom: 19 }).addTo(state.miniMap);
    state.miniMarker = L.marker([lat, lng], { draggable: true }).addTo(state.miniMap);
    state.miniMarker.on("dragend", async () => {
      const pos = state.miniMarker.getLatLng();
      setFormCoords(pos.lat, pos.lng, false);
      await autoFillAddressFromCoords(pos.lat, pos.lng);
    });
  } else {
    state.miniMap.setView([lat, lng], 18, { animate: false });
    state.miniMarker.setLatLng([lat, lng]);
  }

  setTimeout(() => {
    if (state.miniMap) state.miniMap.invalidateSize();
  }, 150);
}

function setFormCoords(lat, lng, refreshMiniMap = true) {
  document.getElementById("formLat").value = Number(lat).toFixed(6);
  document.getElementById("formLng").value = Number(lng).toFixed(6);
  document.getElementById("coordsLabel").textContent = `${Number(lat).toFixed(5)}, ${Number(lng).toFixed(5)} (agganciato alla strada)`;
  if (refreshMiniMap) {
    updateMiniMap(lat, lng);
  } else {
    const svLink = document.getElementById("modalStreetViewLink");
    if (svLink) {
      svLink.href = `https://www.google.com/maps/@?api=1&map_action=pano&viewpoint=${Number(lat).toFixed(6)},${Number(lng).toFixed(6)}`;
    }
  }
}

async function snapFormAddressToRoad() {
  const address = document.getElementById("formAddress").value.trim();
  const city = document.getElementById("formCity").value.trim();
  if (address.length < 3) {
    showToast("Inserisci prima una via e un numero civico (es. Via Tuscolana 420)", "info");
    return;
  }

  const btn = document.getElementById("snapAddressBtn");
  const prevText = btn.textContent;
  btn.disabled = true;
  btn.textContent = "Cerco...";

  try {
    const params = new URLSearchParams({ address });
    if (city) params.set("city", city);
    const res = await fetch(`/api/snap-address?${params.toString()}`);
    const data = await res.json();
    if (!res.ok) {
      showToast(data.detail || "Indirizzo non trovato sulla strada", "error");
      return;
    }

    setFormCoords(data.lat, data.lng, true);
    const roadMsg = data.road_name ? `su ${data.road_name}` : "sul bordo strada";
    document.getElementById("coordsLabel").textContent = `${data.lat.toFixed(5)}, ${data.lng.toFixed(5)} · ${roadMsg}`;
    showToast(`Pin posizionato correttamente ${roadMsg}! Verifica su Street View`, "success");
  } catch {
    showToast("Errore durante la ricerca dell'indirizzo", "error");
  } finally {
    btn.disabled = false;
    btn.textContent = prevText;
  }
}

function startPickOnMap() {
  state.pickMode = true;
  document.getElementById("machineModal").classList.add("hidden");
  document.getElementById("pickModeBanner").classList.remove("hidden");
  document.getElementById("map").style.cursor = "crosshair";
}

function cancelPickOnMap() {
  state.pickMode = false;
  document.getElementById("pickModeBanner").classList.add("hidden");
  document.getElementById("map").style.cursor = "";
  document.getElementById("machineModal").classList.remove("hidden");
}

async function autoFillAddressFromCoords(lat, lng) {
  try {
    const res = await fetch(`/api/reverse-geocode?lat=${lat.toFixed(6)}&lng=${lng.toFixed(6)}`);
    if (!res.ok) return;
    const data = await res.json();
    const addrInput = document.getElementById("formAddress");
    const cityInput = document.getElementById("formCity");
    if (data.address && !addrInput.value.trim()) {
      addrInput.value = data.address;
    }
    if (data.city && !cityInput.value.trim()) {
      cityInput.value = data.city;
    }
  } catch {
    // Non bloccante
  }
}

async function finishPickOnMap(lat, lng) {
  state.pickMode = false;
  document.getElementById("pickModeBanner").classList.add("hidden");
  document.getElementById("map").style.cursor = "";

  let finalLat = lat;
  let finalLng = lng;
  try {
    const snapRes = await fetch(`/api/snap-point?lat=${lat.toFixed(6)}&lng=${lng.toFixed(6)}`);
    if (snapRes.ok) {
      const snapped = await snapRes.json();
      finalLat = snapped.lat;
      finalLng = snapped.lng;
    }
  } catch {
    // fallback alle coordinate scelte
  }

  document.getElementById("machineModal").classList.remove("hidden");
  setFormCoords(finalLat, finalLng, true);
  showToast("Pin agganciato alla strada! Recupero indirizzo...", "info");
  await autoFillAddressFromCoords(finalLat, finalLng);
}

async function handleFormSubmit(e) {
  e.preventDefault();
  const machineId = document.getElementById("formMachineId").value;
  const lat = parseFloat(document.getElementById("formLat").value);
  const lng = parseFloat(document.getElementById("formLng").value);

  if (Number.isNaN(lat) || Number.isNaN(lng)) {
    showToast("Seleziona prima una posizione sulla mappa", "error");
    return;
  }

  const changeVal = document.getElementById("formGivesChange").value;
  const statusEl = document.querySelector('input[name="status"]:checked');

  const payload = {
    name: document.getElementById("formName").value.trim(),
    address: document.getElementById("formAddress").value.trim(),
    city: document.getElementById("formCity").value.trim() || null,
    status: statusEl ? statusEl.value : "WORKING",
    accepts_card: document.getElementById("formCard").checked,
    accepts_contactless: document.getElementById("formContactless").checked,
    accepts_cash: document.getElementById("formCash").checked,
    gives_change: changeVal === "true" ? true : changeVal === "false" ? false : null,
    hours_mode: document.getElementById("formHoursMode").value,
    reads_health_card: document.getElementById("formHealthCard").checked,
    reads_cie: document.getElementById("formCie").checked,
    has_cigarettes: document.getElementById("formCigarettes").checked,
    has_iqos_terea: document.getElementById("formIqos").checked,
    has_vape: document.getElementById("formVape").checked,
    has_rolling_tobacco: document.getElementById("formRolling").checked,
    has_services: document.getElementById("formServices").checked,
    notes: document.getElementById("formNotes").value.trim() || null,
    website: document.getElementById("formWebsite").value,
  };

  if (!machineId) {
    payload.lat = lat;
    payload.lng = lng;
    const osmId = document.getElementById("formOsmId").value;
    if (osmId) payload.osm_id = osmId;
  }

  const submitBtn = document.getElementById("submitMachineBtn");
  submitBtn.disabled = true;

  try {
    const url = machineId ? `/api/machines/${machineId}` : "/api/machines";
    const method = machineId ? "PATCH" : "POST";
    const res = await fetch(url, {
      method,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    if (!res.ok) {
      showToast(data.detail || "Controlla i campi inseriti", "error");
      return;
    }

    closeModal();
    // Rimuove eventuale pin OSM ora rivendicato
    if (data.osm_id) {
      state.osmItems = state.osmItems.filter((item) => item.osm_id !== data.osm_id);
      renderOsmMarkers();
    }
    await fetchMachines();
    state.map.setView([data.lat, data.lng], Math.max(state.map.getZoom(), 15));
    await openMachineDetail(data.id);
    showToast(machineId ? "Scheda aggiornata!" : "Macchinetta aggiunta alla mappa!", "success");
  } catch {
    showToast("Errore di connessione al server", "error");
  } finally {
    submitBtn.disabled = false;
  }
}

function placeUserLocation(latitude, longitude, accuracy = 80, approximate = false, forForm = false) {
  if (forForm) {
    setFormCoords(latitude, longitude);
    autoFillAddressFromCoords(latitude, longitude);
    showToast(
      approximate ? "Posizione approssimata da rete (affina su mappa se serve)" : "Coordinate GPS impostate",
      approximate ? "info" : "success"
    );
    return;
  }

  const targetZoom = approximate ? 14 : 16;
  state.map.setView([latitude, longitude], targetZoom);
  if (state.userMarker) state.userMarker.remove();
  if (state.userAccuracyCircle) state.userAccuracyCircle.remove();

  state.userAccuracyCircle = L.circle([latitude, longitude], {
    radius: Math.min(Math.max(accuracy, 30), approximate ? 1500 : 250),
    color: "#2563eb",
    fillColor: "#3b82f6",
    fillOpacity: 0.12,
    weight: 1,
  }).addTo(state.map);

  state.userMarker = L.circleMarker([latitude, longitude], {
    radius: 8,
    fillColor: "#2563eb",
    color: "#ffffff",
    weight: 3,
    fillOpacity: 1,
  })
    .bindTooltip(approximate ? "Posizione stimata (rete)" : "Sei qui", { direction: "top" })
    .addTo(state.map);

  showToast(
    approximate
      ? "Posizione stimata dalla rete (su PC senza GPS). Carico i tabaccai vicini..."
      : "Posizione trovata! Carico i tabaccai della zona...",
    "info"
  );
  setTimeout(() => loadOsmInCurrentView(), 350);
}

async function fallbackIpLocation(forForm = false) {
  try {
    const res = await fetch("/api/ip-location");
    if (!res.ok) throw new Error();
    const loc = await res.json();
    placeUserLocation(loc.lat, loc.lng, 1000, true, forForm);
  } catch {
    showToast("Posizione non rilevabile automaticamente. Cerca la tua città o via nella barra in alto.", "error");
  }
}

function locateUser(forForm = false) {
  const locateBtn = document.getElementById("locateBtn");
  if (!forForm && locateBtn) locateBtn.classList.add("animate-pulse");

  if (!navigator.geolocation) {
    if (!forForm && locateBtn) locateBtn.classList.remove("animate-pulse");
    fallbackIpLocation(forForm);
    return;
  }

  navigator.geolocation.getCurrentPosition(
    (pos) => {
      if (!forForm && locateBtn) locateBtn.classList.remove("animate-pulse");
      const { latitude, longitude, accuracy } = pos.coords;
      placeUserLocation(latitude, longitude, accuracy || 80, false, forForm);
    },
    () => {
      if (!forForm && locateBtn) locateBtn.classList.remove("animate-pulse");
      // Fallback automatico su posizione di rete (molto utile su PC desktop Windows)
      fallbackIpLocation(forForm);
    },
    { enableHighAccuracy: false, timeout: 6000, maximumAge: 60000 }
  );
}

async function handleSearchInput(query) {
  const resultsEl = document.getElementById("searchResults");
  if (!query || query.length < 2) {
    resultsEl.classList.add("hidden");
    resultsEl.innerHTML = "";
    return;
  }

  try {
    const res = await fetch(`/api/geocode?q=${encodeURIComponent(query)}`);
    const places = await res.json();
    if (!places.length) {
      resultsEl.innerHTML = `<div class="px-3 py-2.5 text-xs text-slate-400">Nessun risultato trovato in Italia</div>`;
      resultsEl.classList.remove("hidden");
      return;
    }

    resultsEl.innerHTML = places
      .map(
        (p, idx) => `
        <button type="button" data-idx="${idx}" class="w-full text-left px-3 py-2.5 text-xs hover:bg-emerald-50 text-slate-700 flex items-center gap-2 transition">
          <i data-lucide="map-pin" class="w-3.5 h-3.5 text-emerald-600 shrink-0"></i>
          <span class="truncate">${escapeHtml(p.display_name)}</span>
        </button>`
      )
      .join("");

    resultsEl.querySelectorAll("button").forEach((btn) => {
      btn.addEventListener("click", () => {
        const place = places[Number(btn.dataset.idx)];
        state.map.setView([place.lat, place.lng], 15);
        resultsEl.classList.add("hidden");
        document.getElementById("searchInput").value = place.display_name.split(",")[0];
      });
    });

    resultsEl.classList.remove("hidden");
    lucide.createIcons();
  } catch {
    resultsEl.classList.add("hidden");
  }
}

function bindEvents() {
  // Filter chips
  document.querySelectorAll(".filter-chip").forEach((chip) => {
    chip.addEventListener("click", () => {
      const key = chip.dataset.filter;
      state.filters[key] = !state.filters[key];
      chip.classList.toggle("active", state.filters[key]);
      fetchMachines();
    });
  });

  // Search bar with debounce
  const searchInput = document.getElementById("searchInput");
  searchInput.addEventListener("input", () => {
    clearTimeout(state.searchTimer);
    const q = searchInput.value.trim();
    state.searchTimer = setTimeout(() => handleSearchInput(q), 350);
  });

  document.addEventListener("click", (e) => {
    if (!e.target.closest("#searchInput") && !e.target.closest("#searchResults")) {
      document.getElementById("searchResults").classList.add("hidden");
    }
  });

  // Contactless automatically implies card
  document.getElementById("formContactless").addEventListener("change", (e) => {
    if (e.target.checked) {
      document.getElementById("formCard").checked = true;
    }
  });

  document.getElementById("mapStyleStreets").addEventListener("click", () => setMapStyle("streets"));
  document.getElementById("mapStyleSatellite").addEventListener("click", () => setMapStyle("satellite"));
  document.getElementById("locateBtn").addEventListener("click", () => locateUser(false));
  document.getElementById("loadOsmBtn").addEventListener("click", () => loadOsmInCurrentView(false));
  document.getElementById("addMachineFab").addEventListener("click", () => openCreateModal());
  document.getElementById("closeModalBtn").addEventListener("click", closeModal);
  document.getElementById("pickOnMapBtn").addEventListener("click", startPickOnMap);
  document.getElementById("cancelPickBtn").addEventListener("click", cancelPickOnMap);
  document.getElementById("useMyGpsBtn").addEventListener("click", () => locateUser(true));
  document.getElementById("snapAddressBtn").addEventListener("click", snapFormAddressToRoad);
  document.getElementById("formAddress").addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      snapFormAddressToRoad();
    }
  });
  document.getElementById("machineForm").addEventListener("submit", handleFormSubmit);
}

window.addEventListener("DOMContentLoaded", async () => {
  lucide.createIcons();
  initMap();
  bindEvents();
  await fetchMachines();
  loadOsmInCurrentView(true);

  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("/static/sw.js").catch(() => {});
  }
});
