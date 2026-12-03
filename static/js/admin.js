/* =========================================================
   admin.js — ShuttleSync Admin Command Center
   Handles: nav tabs, sidebar collapse, search/filters,
            KPI cards, fleet overview, admin map, tables,
            live emergency polling, auto-refresh
   ========================================================= */
"use strict";

const API = "";
const REFRESH_INTERVAL = 60; // seconds
const EMERGENCY_POLL_INTERVAL = 15; // seconds

let refreshCountdown = REFRESH_INTERVAL;
let refreshTimer  = null;
let countdownTimer = null;
let adminMap      = null;
let busMapMarkers = {};   // bus_id -> L.Marker
let emergencyPollTimer = null;

// Cached state for live search & filter pills
let cachedBuses  = [];
let cachedRoutes = [];
let cachedAlerts = [];
let activeBusFilter = "all";
let searchQuery     = "";

// ── DOM helpers ───────────────────────────────────────────
const $ = id => document.getElementById(id);

// ── Sidebar collapse & mobile drawer ──────────────────────
const layoutEl = $("app-layout");
const sidebarToggleBtn = $("btn-sidebar-toggle");
const mobileMenuBtn = $("btn-mobile-menu");
const sidebarBackdrop = $("sidebar-backdrop");

if (sidebarToggleBtn && layoutEl) {
  sidebarToggleBtn.addEventListener("click", () => {
    const collapsed = layoutEl.classList.toggle("sidebar-collapsed");
    sidebarToggleBtn.setAttribute("aria-expanded", String(!collapsed));
    if (adminMap) setTimeout(() => adminMap.invalidateSize(), 220);
  });
}

function closeMobileNav() {
  if (layoutEl) layoutEl.classList.remove("mobile-nav-open");
}

if (mobileMenuBtn && layoutEl) {
  mobileMenuBtn.addEventListener("click", () => {
    layoutEl.classList.toggle("mobile-nav-open");
  });
}
if (sidebarBackdrop) {
  sidebarBackdrop.addEventListener("click", closeMobileNav);
}

// ── Nav tabs ──────────────────────────────────────────────
const PANELS = ["overview", "alerts", "history", "stops", "weekly", "alert_history", "fleet_population"];
const PANEL_TITLES = {
  overview:         "Fleet Overview",
  alerts:           "Emergency Alerts",
  history:          "Trip History",
  stops:            "Stop Load",
  weekly:           "Monthly Summary",
  alert_history:    "Alert History",
  fleet_population: "Fleet Population",
};

function navigateToPanel(target) {
  switchPanel(target);
  document.querySelectorAll(".nav-link").forEach(l => {
    l.classList.toggle("active", l.dataset.panel === target);
  });
  $("page-title").textContent = PANEL_TITLES[target] || target;
  loadPanel(target);
  closeMobileNav();
  if (target === "overview" && adminMap) {
    setTimeout(() => adminMap.invalidateSize(), 150);
  }
}

document.querySelectorAll(".nav-link").forEach(link => {
  link.addEventListener("click", e => {
    e.preventDefault();
    navigateToPanel(link.dataset.panel);
  });
});

if ($("btn-bell-alerts")) {
  $("btn-bell-alerts").addEventListener("click", () => navigateToPanel("alerts"));
}
if ($("btn-open-alerts")) {
  $("btn-open-alerts").addEventListener("click", () => navigateToPanel("alerts"));
}
if ($("btn-banner-view")) {
  $("btn-banner-view").addEventListener("click", () => navigateToPanel("alerts"));
}

function switchPanel(name) {
  PANELS.forEach(p => {
    const el = $("panel-" + p);
    if (el) { el.classList.remove("active"); el.classList.add("hidden"); }
  });
  const active = $("panel-" + name);
  if (active) { active.classList.remove("hidden"); active.classList.add("active"); }
}

// ── Global Search & Filter Pills ──────────────────────────
if ($("global-search")) {
  $("global-search").addEventListener("input", e => {
    searchQuery = (e.target.value || "").trim().toLowerCase();
    renderBusCards(cachedBuses, cachedRoutes);
    filterVisibleTables();
  });
}

document.querySelectorAll(".filter-pill").forEach(pill => {
  pill.addEventListener("click", () => {
    document.querySelectorAll(".filter-pill").forEach(p => p.classList.remove("active"));
    pill.classList.add("active");
    activeBusFilter = pill.dataset.filter || "all";
    renderBusCards(cachedBuses, cachedRoutes);
  });
});

function filterVisibleTables() {
  document.querySelectorAll("table tbody tr").forEach(tr => {
    if (tr.querySelector(".tbl-empty")) return;
    if (!searchQuery) {
      tr.style.display = "";
      return;
    }
    const text = tr.textContent.toLowerCase();
    tr.style.display = text.includes(searchQuery) ? "" : "none";
  });
}

// ── Refresh cycle ──────────────────────────────────────────
function startAutoRefresh() {
  refreshCountdown = REFRESH_INTERVAL;
  refreshTimer    = setInterval(refreshAll, REFRESH_INTERVAL * 1000);
  countdownTimer  = setInterval(() => {
    refreshCountdown = Math.max(0, refreshCountdown - 1);
    $("refresh-countdown").textContent = refreshCountdown + "s";
  }, 1000);
}

function resetCountdown() {
  refreshCountdown = REFRESH_INTERVAL;
}

$("btn-refresh").addEventListener("click", () => {
  resetCountdown();
  refreshAll();
});

function refreshAll() {
  resetCountdown();
  const active = document.querySelector(".nav-link.active");
  const panel  = active ? active.dataset.panel : "overview";
  loadPanel(panel);
  $("last-refresh").textContent = "Updated " + new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

// ── Load panel data ────────────────────────────────────────
function loadPanel(panel) {
  switch (panel) {
    case "overview":         loadOverview();     break;
    case "alerts":           loadAlerts();       break;
    case "history":          loadHistory();      break;
    case "stops":            loadStops();        break;
    case "weekly":           loadWeekly();       break;
    case "alert_history":    loadAlertHistory(); break;
    case "fleet_population":
      if (window.fpReload) {
        const activeTab = document.querySelector(".fp-tab.active")?.dataset.tab || "students";
        if (window.fpReload[activeTab]) window.fpReload[activeTab]();
      }
      break;
  }
}

// ── OVERVIEW ──────────────────────────────────────────────
async function loadOverview() {
  try {
    const [busData, routeData, alertData] = await Promise.all([
      apiGet("/api/admin/bus_status"),
      apiGet("/api/admin/route_stats"),
      apiGet("/api/admin/emergency_alerts"),
    ]);

    cachedBuses  = busData.buses || [];
    cachedRoutes = routeData.routes || [];
    cachedAlerts = alertData.alerts || [];

    updateOverviewKPIs(cachedBuses, cachedRoutes, cachedAlerts);
    renderOverviewFeed(cachedAlerts);
    renderBusCards(cachedBuses, cachedRoutes);

    if (adminMap) {
      updateBusMapMarkers(cachedBuses);
    } else if (typeof L !== "undefined") {
      initAdminMap();
    }
  } catch (err) {
    console.error("Overview load failed:", err);
  }
}

function updateOverviewKPIs(buses, routes, alerts) {
  const totalBuses  = buses.length;
  const activeBuses = buses.filter(b => b.status === "active").length;
  const totalStudents = routes.reduce((acc, r) => acc + (Number(r.student_count) || 0), 0);
  const openAlerts  = alerts.length;

  if ($("kpi-active-val"))   $("kpi-active-val").textContent   = String(activeBuses);
  if ($("kpi-active-sub"))   $("kpi-active-sub").textContent   = `of ${totalBuses} total`;
  if ($("kpi-routes-val"))   $("kpi-routes-val").textContent   = String(routes.length);
  if ($("kpi-students-val")) $("kpi-students-val").textContent = String(totalStudents);
  if ($("live-vehicle-count")) $("live-vehicle-count").textContent = `${totalBuses} synced`;

  if ($("kpi-alerts-val")) {
    $("kpi-alerts-val").textContent = String(openAlerts);
    const sub = $("kpi-alerts-sub");
    const card = $("kpi-sos-card");
    if (openAlerts > 0) {
      sub.textContent = "Requires attention";
      sub.className = "kpi-delta kpi-delta--danger";
      if (card) card.classList.add("kpi-card--sos");
    } else {
      sub.textContent = "All clear";
      sub.className = "kpi-delta kpi-delta--ok";
      if (card) card.classList.remove("kpi-card--sos");
    }
  }

  syncAlertIndicators(alerts);
}

function syncAlertIndicators(alerts) {
  const count = alerts.length;
  [$("nav-alert-badge"), $("top-alert-badge")].forEach(badge => {
    if (!badge) return;
    if (count > 0) {
      badge.textContent = count;
      badge.classList.remove("hidden");
    } else {
      badge.classList.add("hidden");
    }
  });

  const banner = $("sos-persistent-banner");
  const bannerTxt = $("sos-banner-text");
  if (banner && bannerTxt) {
    if (count > 0) {
      const busList = [...new Set(alerts.map(a => a.bus_number || `Bus #${a.bus_id}`))].join(", ");
      bannerTxt.textContent = `${count} unresolved emergency alert${count > 1 ? "s" : ""} (${busList}).`;
      banner.classList.remove("hidden");
    } else {
      banner.classList.add("hidden");
    }
  }
}

function renderOverviewFeed(alerts) {
  const feed = $("overview-alerts-feed");
  if (!feed) return;

  if (!alerts.length) {
    feed.innerHTML = `
      <div class="feed-empty">
        <div class="feed-empty-icon" aria-hidden="true">✓</div>
        <div style="font-weight:700;color:var(--text);margin-bottom:4px;">All Systems Nominal</div>
        <div style="font-size:12px;color:var(--text-muted);">No active SOS or audio emergency alerts detected across the fleet.</div>
      </div>`;
    return;
  }

  const TYPE_LABELS = {
    crash:       "Crash / Impact",
    glass_break: "Glass Break",
    scream:      "Distress / Scream",
    manual:      "Manual SOS",
  };

  feed.innerHTML = alerts.map(a => {
    const label = TYPE_LABELS[a.alert_type] || a.alert_type;
    const conf = a.confidence ? `${(a.confidence * 100).toFixed(0)}% conf.` : "Manual";
    return `
      <div class="feed-item">
        <div class="feed-item-top">
          <span class="status-pill status-pill--critical"><span class="pill-dot">▲</span> ${label}</span>
          <span class="mono" style="font-size:12px;color:var(--text-sec);">${fmtTime(a.timestamp)}</span>
        </div>
        <div style="font-weight:700;font-size:14px;" class="mono">${a.bus_number || "Bus #" + a.bus_id}</div>
        <div style="font-size:12px;color:var(--text-sec);margin-top:2px;">${conf}</div>
        <div class="feed-item-actions">
          <button class="btn btn-danger btn-xs" onclick="resolveAlert(${a.id})">Mark Resolved</button>
          <button class="btn btn-outline btn-xs" onclick="navigateToPanel('alerts')">Details</button>
        </div>
      </div>`;
  }).join("");
}

function renderBusCards(buses, routes) {
  const grid = $("bus-grid");
  if (!buses.length) { grid.innerHTML = '<p class="loading-text">No bus data.</p>'; return; }

  const routeMap = {};
  routes.forEach(r => { routeMap[r.bus_number] = r; });

  const filtered = buses.filter(b => {
    const active = b.status === "active";
    const emerg  = b.emergency_status === 1;
    if (activeBusFilter === "active" && !active) return false;
    if (activeBusFilter === "inactive" && active) return false;
    if (activeBusFilter === "emergency" && !emerg) return false;

    if (searchQuery) {
      const route = routeMap[b.bus_number] || {};
      const hay = `${b.bus_number} ${route.route_name || ""} ${route.region || ""}`.toLowerCase();
      if (!hay.includes(searchQuery)) return false;
    }
    return true;
  });

  if (!filtered.length) {
    grid.innerHTML = '<p class="loading-text">No shuttles match the current filter.</p>';
    return;
  }

  grid.innerHTML = filtered.map(b => {
    const route   = routeMap[b.bus_number] || {};
    const active  = b.status === "active";
    const emerg   = b.emergency_status === 1;
    const locTxt  = (b.latitude && b.longitude)
      ? `${Number(b.latitude).toFixed(4)}, ${Number(b.longitude).toFixed(4)}`
      : "No GPS fix";
    return `
      <div class="bus-card ${emerg ? "bus-card--emergency" : ""}">
        <div class="bus-card-top">
          <div class="bus-card-number">${b.bus_number}</div>
          ${emerg ? '<span class="sos-badge">▲ SOS</span>' : ""}
        </div>
        <div class="bus-card-route" title="${route.route_name || ""}">${route.route_name || "Unassigned route"}</div>
        <div class="bus-card-status ${active ? "active" : "inactive"}">
          <span class="status-icon" aria-hidden="true">${active ? "●" : "○"}</span>
          <span>${active ? "Active" : "Inactive"}</span>
        </div>
        <div class="bus-card-loc">${locTxt}</div>
        ${b.last_seen ? `<div class="bus-card-loc">Sync: ${fmtTime(b.last_seen)}</div>` : ""}
      </div>`;
  }).join("");
}

// Anti-Gravity glowing route palette
const ROUTE_COLORS = [
  "#22D3EE", "#8B5CF6", "#EC4899", "#F97316", "#4ADE80", "#38BDF8",
  "#A78BFA", "#F472B6", "#FB923C", "#2DD4BF", "#60A5FA", "#C084FC"
];

// ── ADMIN MAP ──────────────────────────────────────────────
window.initMap = function() { initAdminMap(); };

document.addEventListener("DOMContentLoaded", () => {
  if (typeof L !== "undefined") initAdminMap();
});

async function initAdminMap() {
  if (adminMap) return;

  adminMap = L.map("admin-map", { zoomControl: false }).setView([10.65, 76.45], 9);
  L.control.zoom({ position: "bottomright" }).addTo(adminMap);
  L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19,
    attribution: "© OpenStreetMap contributors"
  }).addTo(adminMap);

  try {
    const data = await apiGet("/api/admin/all_routes_stops");
    if (data.routes) {
      const drawPromises = data.routes.map(async (route) => {
        const color = ROUTE_COLORS[(route.route_id - 1) % ROUTE_COLORS.length];
        const stops = route.stops;
        if (!stops || stops.length < 2) return;

        const routeLatLngs = stops.map(s => [s.latitude, s.longitude]);

        L.polyline(routeLatLngs, {
          color,
          weight: 3,
          opacity: 0.85,
          lineJoin: "round",
          lineCap: "round"
        }).bindTooltip(route.route_name, { sticky: true }).addTo(adminMap);

        stops.forEach((s) => {
          const isCollege = s.stop_name.includes("Nehru College") ||
                            s.stop_name.includes("NCERC") ||
                            s.stop_name.includes("JCET");

          L.circleMarker([s.latitude, s.longitude], {
            radius:      isCollege ? 7 : 4.5,
            color:       isCollege ? "#4ADE80" : "#0A0A14",
            weight:      isCollege ? 2.5 : 1.5,
            fillColor:   isCollege ? "#0A0A14" : color,
            fillOpacity: 1.0,
            opacity:     1.0
          })
          .bindPopup(`<b>${s.stop_name}</b><br>${route.route_name}<br>Stop ${s.stop_order}`)
          .addTo(adminMap);
        });
      });
      await Promise.all(drawPromises);
    }
  } catch (err) {
    console.error("Admin route draw failed:", err);
  }

  const busData = await apiGet("/api/admin/bus_status");
  if (busData.buses) updateBusMapMarkers(busData.buses);
}

function updateBusMapMarkers(buses) {
  if (!adminMap) return;
  buses.forEach(b => {
    if (!b.latitude || !b.longitude) return;
    const pos        = [Number(b.latitude), Number(b.longitude)];
    const isEmerg    = b.emergency_status === 1;
    const statusDot  = isEmerg ? "#EF4444" : (b.status === "active" ? "#4ADE80" : "#94A3B8");
    const popupText  = `<b>${b.bus_number}</b><br>Status: ${b.status}${isEmerg ? '<br><b style="color:#EF4444">▲ EMERGENCY SOS</b>' : ""}`;
    const iconHtml   = isEmerg
      ? `<div style="display:inline-flex;align-items:center;gap:4px;background:#12121F;border:2px solid #EF4444;color:#FEE2E2;padding:2px 7px;border-radius:999px;font-family:'JetBrains Mono',monospace;font-size:11px;font-weight:700;white-space:nowrap;box-shadow:0 0 12px rgba(239,68,68,0.75);animation:sos-map-flash 0.6s ease-in-out infinite alternate"><span style="width:7px;height:7px;border-radius:50%;background:#EF4444;"></span>${b.bus_number}</div>`
      : `<div style="display:inline-flex;align-items:center;gap:4px;background:#12121F;border:1.5px solid ${statusDot};color:#F1F5F9;padding:2px 7px;border-radius:999px;font-family:'JetBrains Mono',monospace;font-size:11px;font-weight:600;white-space:nowrap;box-shadow:0 2px 8px rgba(0,0,0,0.6)"><span style="width:7px;height:7px;border-radius:50%;background:${statusDot};"></span>${b.bus_number}</div>`;

    const icon = L.divIcon({
      html: iconHtml,
      className: isEmerg ? "custom-bus-icon sos-flash-icon" : "custom-bus-icon",
      iconSize: [86, 24],
      iconAnchor: [43, 12]
    });
    if (busMapMarkers[b.id]) {
      busMapMarkers[b.id].setLatLng(pos).setIcon(icon).getPopup().setContent(popupText);
    } else {
      busMapMarkers[b.id] = L.marker(pos, { icon }).bindPopup(popupText).addTo(adminMap);
    }
  });
}

// ── HISTORY ───────────────────────────────────────────────
async function loadHistory() {
  const data = await apiGet("/api/admin/passenger_history", { days: 30 });
  const tbody = document.querySelector("#tbl-history tbody");
  if (!data.history || !data.history.length) {
    tbody.innerHTML = '<tr><td colspan="5" class="tbl-empty">No history found.</td></tr>';
    return;
  }
  tbody.innerHTML = data.history.map(h => `
    <tr>
      <td class="mono">${h.trip_date}</td>
      <td class="mono" style="font-weight:600;">${h.bus_number}</td>
      <td class="mono">${h.duration_minutes != null ? h.duration_minutes.toFixed(0) : "—"}</td>
      <td class="mono">${h.peak_passenger_count ?? "—"}</td>
      <td><span class="status-pill status-pill--resolved">${h.direction}</span></td>
    </tr>`).join("");
  filterVisibleTables();
}

// ── STOP LOAD ─────────────────────────────────────────────
async function loadStops() {
  const data = await apiGet("/api/admin/stop_load");
  const tbody = document.querySelector("#tbl-stops tbody");
  if (!data.stops || !data.stops.length) {
    tbody.innerHTML = '<tr><td colspan="5" class="tbl-empty">No stop data.</td></tr>';
    return;
  }
  const maxCount = Math.max(...data.stops.map(s => s.student_count), 1);
  tbody.innerHTML = data.stops.map((s, i) => {
    const pct = Math.round((s.student_count / maxCount) * 100);
    return `
      <tr>
        <td class="mono">${i + 1}</td>
        <td style="font-weight:600;">${s.stop_name}</td>
        <td style="color:var(--text-sec);">${s.route_name}</td>
        <td class="mono">${s.student_count}</td>
        <td>
          <div class="load-bar-wrap">
            <div class="load-bar" style="width:${pct}px"></div>
            <span class="load-num">${s.student_count}</span>
          </div>
        </td>
      </tr>`;
  }).join("");
  filterVisibleTables();
}

// ── WEEKLY SUMMARY ────────────────────────────────────────
async function loadWeekly() {
  const data = await apiGet("/api/admin/weekly_summary");
  const tbody = document.querySelector("#tbl-weekly tbody");
  if (!data.summary || !data.summary.length) {
    tbody.innerHTML = '<tr><td colspan="5" class="tbl-empty">No weekly data yet.</td></tr>';
    return;
  }
  tbody.innerHTML = data.summary.map(r => `
    <tr>
      <td class="mono" style="font-weight:600;">${r.bus_number}</td>
      <td style="color:var(--text-sec);">${r.route_name}</td>
      <td class="mono">${r.trips_in_period ?? 0}</td>
      <td class="mono">${r.avg_duration_min ?? "—"}</td>
      <td class="mono">${r.avg_passengers ?? "—"}</td>
    </tr>`).join("");
  filterVisibleTables();
}

// ── ALERT HISTORY ───────────────────────────────────────────
async function loadAlertHistory() {
  const data = await apiGet("/api/admin/alert_history");
  const tbody = document.querySelector("#tbl-alert_history tbody");
  if (!data.history || !data.history.length) {
    tbody.innerHTML = '<tr><td colspan="5" class="tbl-empty">No alerts found.</td></tr>';
    return;
  }

  const TYPE_LABELS = {
    crash:       "Crash",
    glass_break: "Glass Break",
    scream:      "Scream",
    manual:      "Manual SOS",
  };

  tbody.innerHTML = data.history.map(p => `
    <tr>
      <td class="mono">${fmtTime(p.timestamp)}</td>
      <td class="mono" style="font-weight:600;">${p.bus_number}</td>
      <td>${TYPE_LABELS[p.alert_type] || p.alert_type}</td>
      <td class="mono">${p.confidence ? (p.confidence * 100).toFixed(0) + "%" : "—"}</td>
      <td>${p.resolved
        ? '<span class="status-pill status-pill--resolved"><span class="pill-dot">✓</span> Resolved</span>'
        : '<span class="status-pill status-pill--critical"><span class="pill-dot">▲</span> Active</span>'}</td>
    </tr>`).join("");
  filterVisibleTables();
}

// ── EMERGENCY ALERTS ──────────────────────────────────────
async function loadAlerts() {
  const data = await apiGet("/api/admin/emergency_alerts");
  cachedAlerts = data.alerts || [];
  renderAlerts(cachedAlerts);
}

function renderAlerts(alerts) {
  const container = $("alerts-container");
  syncAlertIndicators(alerts);

  if (!alerts.length) {
    container.innerHTML = '<p class="loading-text">✓ No active emergencies. All clear.</p>';
    return;
  }

  const TYPE_LABELS = {
    crash:       "▲ Crash / Impact",
    glass_break: "▲ Glass Break",
    scream:      "▲ Distress / Scream",
    manual:      "▲ Manual SOS",
  };

  container.innerHTML = alerts.map(a => {
    const typeLabel = TYPE_LABELS[a.alert_type] || a.alert_type;
    const mapLink   = (a.latitude && a.longitude)
      ? `<a href="https://www.openstreetmap.org/?mlat=${a.latitude}&mlon=${a.longitude}&zoom=16" target="_blank" rel="noopener" class="alert-map-link">Open on Map (${Number(a.latitude).toFixed(4)}, ${Number(a.longitude).toFixed(4)})</a>`
      : '<span style="color:var(--text-muted)">Location N/A</span>';
    const audioBtn  = a.audio_path
      ? `<button class="btn btn-sm btn-outline" onclick="playAlertAudio(${a.id})">Play Audio</button>`
      : "";
    return `
      <div class="alert-card" id="alert-card-${a.id}">
        <div class="alert-card-header">
          <span class="alert-type-badge">${typeLabel}</span>
          <span class="alert-bus">Bus ${a.bus_number}</span>
          <span class="alert-time">${fmtTime(a.timestamp)}</span>
        </div>
        <div class="alert-card-body">
          ${mapLink}
          ${a.confidence ? `<span class="alert-confidence">Model confidence: ${(a.confidence * 100).toFixed(0)}%</span>` : ""}
        </div>
        <div class="alert-card-actions">
          ${audioBtn}
          <button class="btn btn-sm btn-danger" onclick="resolveAlert(${a.id})">✓ Mark Resolved</button>
        </div>
      </div>`;
  }).join("");
}

window.resolveAlert = async function(alertId) {
  try {
    const data = await fetch("/api/admin/resolve_alert", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ alert_id: alertId }),
    }).then(r => r.json());

    if (data.success) {
      const card = $(`alert-card-${alertId}`);
      if (card) card.remove();
      showSOSToast("✓ Alert resolved");
      loadAlerts();
      loadOverview();
    } else {
      alert(data.error || "Could not resolve alert");
    }
  } catch (err) {
    alert("Connection error: " + err.message);
  }
};

window.playAlertAudio = function(alertId) {
  alert("Audio clips are stored locally in the audio_clips/ folder. Check the database for the audio_path field of alert #" + alertId);
};

function showSOSToast(msg) {
  const t = $("sos-toast");
  t.textContent = msg;
  t.classList.remove("hidden");
  setTimeout(() => t.classList.add("hidden"), 3000);
}

// ── Emergency Background Poll (every 15 s) ────────────────
async function pollEmergencies() {
  try {
    const data = await apiGet("/api/admin/emergency_alerts");
    cachedAlerts = data.alerts || [];
    syncAlertIndicators(cachedAlerts);
    renderOverviewFeed(cachedAlerts);

    const busData = await apiGet("/api/admin/bus_status");
    if (busData.buses) {
      cachedBuses = busData.buses;
      updateBusMapMarkers(cachedBuses);
    }
  } catch { /* silent fail */ }
}

// ── Utility ───────────────────────────────────────────────
async function apiGet(path, params = {}) {
  const qs = new URLSearchParams(
    Object.fromEntries(Object.entries(params).filter(([, v]) => v != null))
  ).toString();
  const r = await fetch(API + path + (qs ? "?" + qs : ""));
  return r.json();
}

function fmtTime(iso) {
  if (!iso) return "—";
  try { return new Date(iso).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }); }
  catch { return iso; }
}

// ── Boot ──────────────────────────────────────────────────
loadOverview();
startAutoRefresh();
emergencyPollTimer = setInterval(pollEmergencies, EMERGENCY_POLL_INTERVAL * 1000);
pollEmergencies();
$("last-refresh").textContent = "Updated " + new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });


/* ═══════════════════════════════════════════════════════════════════════════
   FLEET POPULATION MODULE
   Handles Students / Drivers tables and Route Builder
════════════════════════════════════════════════════════════════════════════ */

(function () {
  'use strict';

  /* ── Helpers ── */
  function esc(str) {
    return String(str ?? '').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
  }
  function showModal(id) { document.getElementById(id).classList.remove('hidden'); }
  function hideModal(id) { document.getElementById(id).classList.add('hidden'); }
  function toast(msg, ok = true) {
    const t = document.getElementById('sos-toast');
    if (!t) return;
    t.textContent = msg;
    t.className = 'sos-toast ' + (ok ? 'sos-toast--ok' : 'sos-toast--err');
    t.classList.remove('hidden');
    setTimeout(() => t.classList.add('hidden'), 3500);
  }

  /* modal close buttons */
  document.querySelectorAll('[data-close]').forEach(btn => {
    btn.addEventListener('click', () => hideModal(btn.dataset.close));
  });
  document.querySelectorAll('.fp-modal-overlay').forEach(overlay => {
    overlay.addEventListener('click', e => {
      if (e.target === overlay) overlay.classList.add('hidden');
    });
  });

  /* ── API fetch helper ── */
  async function api(method, url, body) {
    const opts = { method, headers: { 'Content-Type': 'application/json' } };
    if (body) opts.body = JSON.stringify(body);
    const r = await fetch(url, opts);
    return r.json();
  }

  /* ══════════════════════════════════════════════════════
     STUDENTS
  ══════════════════════════════════════════════════════ */
  let allStudents = [];
  let studentPage = 1;
  const studentPageSize = 15;

  async function loadStudents() {
    const tbody = document.getElementById('student-tbody');
    tbody.innerHTML = '<tr><td colspan="6" class="tbl-empty">Loading…</td></tr>';
    const data = await api('GET', '/api/admin/fp/students');
    allStudents = data.students || [];
    renderStudents();
  }

  function renderStudents() {
    const q = (document.getElementById('student-search')?.value || '').toLowerCase();
    const filtered = allStudents.filter(s =>
      (s.full_name || '').toLowerCase().includes(q) ||
      (s.student_code || '').toLowerCase().includes(q) ||
      (s.stop_name || '').toLowerCase().includes(q) ||
      (s.bus_number || '').toLowerCase().includes(q)
    );
    const totalPages = Math.max(1, Math.ceil(filtered.length / studentPageSize));
    studentPage = Math.min(studentPage, totalPages);
    const slice = filtered.slice((studentPage - 1) * studentPageSize, studentPage * studentPageSize);
    const tbody = document.getElementById('student-tbody');
    if (!slice.length) {
      tbody.innerHTML = '<tr><td colspan="6" class="tbl-empty">No students found.</td></tr>';
    } else {
      tbody.innerHTML = slice.map(s => `
        <tr>
          <td>${esc(s.full_name)}</td>
          <td class="mono">${esc(s.student_code)}</td>
          <td class="mono">${esc(s.bus_number || '—')}</td>
          <td>${esc(s.stop_name || '—')}</td>
          <td>${esc(s.region || '—')}</td>
          <td><div class="tbl-actions">
            <button class="tbl-btn tbl-btn--edit" data-action="edit-student" data-id="${s.id}">Edit</button>
            <button class="tbl-btn tbl-btn--del"  data-action="del-student"  data-id="${s.id}" data-name="${esc(s.full_name)}">Remove</button>
          </div></td>
        </tr>`).join('');
    }
    renderPagination('student-pagination', filtered.length, studentPageSize, studentPage, p => { studentPage = p; renderStudents(); });
  }

  /* search */
  document.getElementById('student-search')?.addEventListener('input', () => { studentPage = 1; renderStudents(); });

  /* ── Add student button ── */
  document.getElementById('btn-add-student')?.addEventListener('click', async () => {
    document.getElementById('student-modal-title').textContent = 'Add Student';
    document.getElementById('student-modal-id').value = '';
    document.getElementById('sm-name').value = '';
    document.getElementById('sm-code').value = '';
    document.getElementById('sm-pass').value = '';
    await populateBusSelect('sm-bus');
    document.getElementById('sm-stop').innerHTML = '<option value="">— select bus first —</option>';
    showModal('student-modal');
  });

  /* bus → stop cascade */
  document.getElementById('sm-bus')?.addEventListener('change', async function () {
    await populateStopSelect('sm-stop', this.value);
  });

  /* save student */
  document.getElementById('btn-student-save')?.addEventListener('click', async () => {
    const id    = document.getElementById('student-modal-id').value;
    const body  = {
      full_name:    document.getElementById('sm-name').value.trim(),
      student_code: document.getElementById('sm-code').value.trim(),
      password:     document.getElementById('sm-pass').value,
      bus_id:       document.getElementById('sm-bus').value,
      stop_id:      document.getElementById('sm-stop').value,
    };
    if (!body.full_name || !body.student_code || !body.bus_id || !body.stop_id) {
      toast('Please fill all required fields.', false); return;
    }
    if (!id && !body.password) { toast('Password is required for new students.', false); return; }
    const url    = id ? `/api/admin/fp/students/${id}` : '/api/admin/fp/students';
    const method = id ? 'PUT' : 'POST';
    const res    = await api(method, url, body);
    if (res.success) { hideModal('student-modal'); toast(res.message); loadStudents(); }
    else toast(res.error || 'Failed to save student.', false);
  });

  /* edit / delete via table delegation */
  document.getElementById('student-tbody')?.addEventListener('click', async e => {
    const btn = e.target.closest('[data-action]');
    if (!btn) return;
    const { action, id, name } = btn.dataset;

    if (action === 'edit-student') {
      const s = allStudents.find(x => String(x.id) === id);
      if (!s) return;
      document.getElementById('student-modal-title').textContent = 'Edit Student';
      document.getElementById('student-modal-id').value = s.id;
      document.getElementById('sm-name').value = s.full_name;
      document.getElementById('sm-code').value = s.student_code;
      document.getElementById('sm-pass').value = '';
      await populateBusSelect('sm-bus', s.bus_id);
      await populateStopSelect('sm-stop', s.bus_id, s.stop_id);
      showModal('student-modal');
    }
    if (action === 'del-student') {
      openConfirm(`Delete student "${name}"? This cannot be undone.`, async () => {
        const res = await api('DELETE', `/api/admin/fp/students/${id}`);
        if (res.success) { toast(res.message); loadStudents(); }
        else toast(res.error || 'Delete failed.', false);
      });
    }
  });

  /* ══════════════════════════════════════════════════════
     DRIVERS
  ══════════════════════════════════════════════════════ */
  let allDrivers = [];
  let driverPage = 1;
  const driverPageSize = 15;

  async function loadDrivers() {
    const tbody = document.getElementById('driver-tbody');
    tbody.innerHTML = '<tr><td colspan="6" class="tbl-empty">Loading…</td></tr>';
    const data = await api('GET', '/api/admin/fp/drivers');
    allDrivers = data.drivers || [];
    renderDrivers();
  }

  function renderDrivers() {
    const q = (document.getElementById('driver-search')?.value || '').toLowerCase();
    const filtered = allDrivers.filter(d =>
      (d.full_name || '').toLowerCase().includes(q) ||
      (d.driver_code || '').toLowerCase().includes(q) ||
      (d.bus_number || '').toLowerCase().includes(q)
    );
    const totalPages = Math.max(1, Math.ceil(filtered.length / driverPageSize));
    driverPage = Math.min(driverPage, totalPages);
    const slice = filtered.slice((driverPage - 1) * driverPageSize, driverPage * driverPageSize);
    const tbody = document.getElementById('driver-tbody');
    if (!slice.length) {
      tbody.innerHTML = '<tr><td colspan="6" class="tbl-empty">No drivers found.</td></tr>';
    } else {
      tbody.innerHTML = slice.map(d => `
        <tr>
          <td>${esc(d.full_name)}</td>
          <td class="mono">${esc(d.driver_code)}</td>
          <td class="mono">${esc(d.bus_number || '—')}</td>
          <td>${esc(d.route_name || '—')}</td>
          <td>${statusPill(d.bus_status)}</td>
          <td><div class="tbl-actions">
            <button class="tbl-btn tbl-btn--edit" data-action="edit-driver" data-id="${d.id}">Edit</button>
            <button class="tbl-btn tbl-btn--del"  data-action="del-driver"  data-id="${d.id}" data-name="${esc(d.full_name)}">Remove</button>
          </div></td>
        </tr>`).join('');
    }
    renderPagination('driver-pagination', filtered.length, driverPageSize, driverPage, p => { driverPage = p; renderDrivers(); });
  }

  function statusPill(status) {
    const active = String(status || '').toLowerCase() === 'active';
    return `<span class="status-pill ${active ? 'status-pill--active' : 'status-pill--idle'}">
      <span class="status-pill--dot"></span>${active ? 'Active' : 'Idle'}</span>`;
  }

  document.getElementById('driver-search')?.addEventListener('input', () => { driverPage = 1; renderDrivers(); });

  document.getElementById('btn-add-driver')?.addEventListener('click', async () => {
    document.getElementById('driver-modal-title').textContent = 'Add Driver';
    document.getElementById('driver-modal-id').value = '';
    document.getElementById('dm-name').value = '';
    document.getElementById('dm-code').value = '';
    document.getElementById('dm-pass').value = '';
    document.getElementById('dm-phone').value = '';
    await populateBusSelect('dm-bus');
    showModal('driver-modal');
  });

  document.getElementById('btn-driver-save')?.addEventListener('click', async () => {
    const id   = document.getElementById('driver-modal-id').value;
    const body = {
      full_name:   document.getElementById('dm-name').value.trim(),
      driver_code: document.getElementById('dm-code').value.trim(),
      password:    document.getElementById('dm-pass').value,
      bus_id:      document.getElementById('dm-bus').value,
      phone:       document.getElementById('dm-phone').value.trim(),
    };
    if (!body.full_name || !body.driver_code || !body.bus_id) {
      toast('Name, code and bus are required.', false); return;
    }
    if (!id && !body.password) { toast('Password is required for new drivers.', false); return; }
    const url    = id ? `/api/admin/fp/drivers/${id}` : '/api/admin/fp/drivers';
    const method = id ? 'PUT' : 'POST';
    const res    = await api(method, url, body);
    if (res.success) { hideModal('driver-modal'); toast(res.message); loadDrivers(); }
    else toast(res.error || 'Failed to save driver.', false);
  });

  document.getElementById('driver-tbody')?.addEventListener('click', async e => {
    const btn = e.target.closest('[data-action]');
    if (!btn) return;
    const { action, id, name } = btn.dataset;
    if (action === 'edit-driver') {
      const d = allDrivers.find(x => String(x.id) === id);
      if (!d) return;
      document.getElementById('driver-modal-title').textContent = 'Edit Driver';
      document.getElementById('driver-modal-id').value = d.id;
      document.getElementById('dm-name').value  = d.full_name;
      document.getElementById('dm-code').value  = d.driver_code;
      document.getElementById('dm-pass').value  = '';
      document.getElementById('dm-phone').value = d.phone || '';
      await populateBusSelect('dm-bus', d.bus_id);
      showModal('driver-modal');
    }
    if (action === 'del-driver') {
      openConfirm(`Delete driver "${name}"? This cannot be undone.`, async () => {
        const res = await api('DELETE', `/api/admin/fp/drivers/${id}`);
        if (res.success) { toast(res.message); loadDrivers(); }
        else toast(res.error || 'Delete failed.', false);
      });
    }
  });

  /* ══════════════════════════════════════════════════════
     ROUTES
  ══════════════════════════════════════════════════════ */
  let allRoutes = [];
  let rbEditId  = null;   // null = new, number = editing existing
  let rbStops   = [];     // [{stop_name, latitude, longitude}]

  async function loadRoutes() {
    const tbody = document.getElementById('routes-tbody');
    tbody.innerHTML = '<tr><td colspan="6" class="tbl-empty">Loading…</td></tr>';
    const data = await api('GET', '/api/admin/fp/routes');
    allRoutes  = data.routes || [];
    renderRoutes();
  }

  function renderRoutes() {
    const tbody = document.getElementById('routes-tbody');
    if (!allRoutes.length) {
      tbody.innerHTML = '<tr><td colspan="6" class="tbl-empty">No routes found.</td></tr>';
      return;
    }
    tbody.innerHTML = allRoutes.map(r => `
      <tr>
        <td>${esc(r.route_name)}</td>
        <td>${esc(r.region || '—')}</td>
        <td class="mono">${esc(r.bus_number || '—')}</td>
        <td class="mono">${r.stop_count ?? 0}</td>
        <td class="mono">${r.student_count ?? 0}</td>
        <td><div class="tbl-actions">
          <button class="tbl-btn tbl-btn--del" data-action="del-route" data-id="${r.id}" data-name="${esc(r.route_name)}">Delete</button>
        </div></td>
      </tr>`).join('');
  }

  document.getElementById('routes-tbody')?.addEventListener('click', async e => {
    const btn = e.target.closest('[data-action]');
    if (!btn) return;
    const { action, id, name } = btn.dataset;
    if (action === 'del-route') {
      openConfirm(`Delete route "${name}" and all its stops? Students on this route will lose their assignment.`, async () => {
        const res = await api('DELETE', `/api/admin/fp/routes/${id}`);
        if (res.success) { toast(res.message); loadRoutes(); }
        else toast(res.error || 'Delete failed.', false);
      });
    }
  });

  /* ── Route Builder ── */
  document.getElementById('btn-add-route')?.addEventListener('click', async () => {
    rbEditId = null; rbStops = [];
    document.getElementById('rb-form-title').textContent = 'New Route';
    document.getElementById('rb-name').value   = '';
    document.getElementById('rb-region').value = '';
    await populateBusSelect('rb-bus');
    renderRbStops();
    document.getElementById('route-builder').classList.remove('hidden');
    document.getElementById('rb-name').focus();
  });

  document.getElementById('btn-rb-cancel')?.addEventListener('click', () => {
    document.getElementById('route-builder').classList.add('hidden');
  });

  document.getElementById('btn-add-stop')?.addEventListener('click', () => {
    rbStops.push({ stop_name: '', latitude: '', longitude: '' });
    renderRbStops();
  });

  function renderRbStops() {
    const list = document.getElementById('rb-stops-list');
    document.getElementById('rb-stop-count').textContent = rbStops.length;
    if (!rbStops.length) {
      list.innerHTML = '<p class="tbl-empty" style="padding:16px 0">No stops added yet. Click "+ Add Stop" to begin.</p>';
      return;
    }
    list.innerHTML = rbStops.map((s, i) => `
      <div class="rb-stop-row" data-stop-idx="${i}">
        <span class="rb-stop-order mono">${i + 1}</span>
        <input class="fp-input rb-stop-name" type="text" placeholder="Stop name" value="${esc(s.stop_name)}" data-idx="${i}" data-field="stop_name"/>
        <input class="fp-input rb-stop-lat" type="number" step="any" placeholder="Latitude" value="${esc(s.latitude)}" data-idx="${i}" data-field="latitude"/>
        <input class="fp-input rb-stop-lon" type="number" step="any" placeholder="Longitude" value="${esc(s.longitude)}" data-idx="${i}" data-field="longitude"/>
        <button class="rb-stop-del" data-del-idx="${i}" aria-label="Remove stop ${i+1}">
          <svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" stroke-width="2.5"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>
        </button>
      </div>`).join('');

    list.querySelectorAll('input[data-idx]').forEach(inp => {
      inp.addEventListener('input', () => {
        rbStops[inp.dataset.idx][inp.dataset.field] = inp.value;
      });
    });
    list.querySelectorAll('[data-del-idx]').forEach(btn => {
      btn.addEventListener('click', () => {
        rbStops.splice(parseInt(btn.dataset.delIdx), 1);
        renderRbStops();
      });
    });
  }

  document.getElementById('rb-bus')?.addEventListener('change', function () {
    const newField = document.getElementById('rb-new-bus-field');
    if (newField) {
      if (this.value === 'new') newField.classList.remove('hidden');
      else newField.classList.add('hidden');
    }
  });

  document.getElementById('btn-rb-save')?.addEventListener('click', async () => {
    const name   = document.getElementById('rb-name').value.trim();
    const region = document.getElementById('rb-region').value.trim();
    const bus_id = document.getElementById('rb-bus').value;
    const new_bus_num = document.getElementById('rb-new-bus-number')?.value.trim();
    if (!name || !bus_id) { toast('Route name and bus are required.', false); return; }
    const payload = {
      route_name: name,
      region,
      bus_id: bus_id === 'new' ? 'new' : parseInt(bus_id),
      new_bus_number: new_bus_num || undefined,
      stops: rbStops.filter(s => s.stop_name)
    };
    const res = await api('POST', '/api/admin/fp/routes', payload);
    if (res.success) {
      document.getElementById('route-builder').classList.add('hidden');
      toast(res.message);
      loadRoutes();
    } else {
      toast(res.error || 'Failed to save route.', false);
    }
  });

  /* ══════════════════════════════════════════════════════
     SHARED HELPERS
  ══════════════════════════════════════════════════════ */

  /* Populate bus dropdown */
  async function populateBusSelect(selectId, selectedId) {
    const sel  = document.getElementById(selectId);
    if (!sel) return;
    const data = await api('GET', '/api/admin/fp/buses');
    const buses = data.buses || [];
    let opts = '<option value="">— select bus —</option>';
    if (selectId === 'rb-bus') {
      opts += '<option value="new">+ Create New Bus</option>';
    }
    opts += buses.map(b => {
      const assigned = b.route_name ? ` (Route: ${b.route_name})` : ' (Unassigned)';
      return `<option value="${b.id}" ${String(b.id) === String(selectedId) ? 'selected' : ''}>${esc(b.bus_number)}${assigned}</option>`;
    }).join('');
    sel.innerHTML = opts;
  }

  /* Populate stop dropdown for a bus */
  async function populateStopSelect(selectId, busId, selectedId) {
    const sel = document.getElementById(selectId);
    if (!sel) return;
    if (!busId) { sel.innerHTML = '<option value="">— select bus first —</option>'; return; }
    const data  = await api('GET', `/api/admin/fp/stops/${busId}`);
    const stops = data.stops || [];
    sel.innerHTML = '<option value="">— select stop —</option>' +
      stops.map(s => `<option value="${s.id}" ${String(s.id) === String(selectedId) ? 'selected' : ''}>${esc(s.stop_name)}</option>`).join('');
  }

  /* Pagination renderer */
  function renderPagination(containerId, total, pageSize, current, onPage) {
    const container = document.getElementById(containerId);
    if (!container) return;
    const pages = Math.max(1, Math.ceil(total / pageSize));
    if (pages <= 1) { container.innerHTML = `<span>${total} record${total !== 1 ? 's' : ''}</span>`; return; }
    let html = `<span>${total} records</span> `;
    html += `<button class="fp-page-btn" ${current <= 1 ? 'disabled' : ''} data-p="${current - 1}">‹</button>`;
    for (let p = 1; p <= pages; p++) {
      if (pages > 7 && Math.abs(p - current) > 2 && p !== 1 && p !== pages) {
        if (p === current - 3 || p === current + 3) html += '<span style="color:var(--text-muted);padding:0 4px">…</span>';
        continue;
      }
      html += `<button class="fp-page-btn ${p === current ? 'active' : ''}" data-p="${p}">${p}</button>`;
    }
    html += `<button class="fp-page-btn" ${current >= pages ? 'disabled' : ''} data-p="${current + 1}">›</button>`;
    container.innerHTML = html;
    container.querySelectorAll('[data-p]').forEach(btn => {
      btn.addEventListener('click', () => onPage(parseInt(btn.dataset.p)));
    });
  }

  /* Confirm modal */
  let confirmCallback = null;
  function openConfirm(msg, cb) {
    document.getElementById('confirm-msg').textContent = msg;
    confirmCallback = cb;
    showModal('confirm-modal');
  }
  document.getElementById('btn-confirm-delete')?.addEventListener('click', () => {
    hideModal('confirm-modal');
    if (confirmCallback) { confirmCallback(); confirmCallback = null; }
  });

  /* ══════════════════════════════════════════════════════
     PANEL ACTIVATION — hook into existing nav system
  ══════════════════════════════════════════════════════ */

  /* Tab switcher within Fleet Population panel */
  document.querySelectorAll('.fp-tab').forEach(tab => {
    tab.addEventListener('click', () => {
      document.querySelectorAll('.fp-tab').forEach(t => { t.classList.remove('active'); t.setAttribute('aria-selected', 'false'); });
      tab.classList.add('active');
      tab.setAttribute('aria-selected', 'true');
      const target = tab.dataset.tab;
      document.querySelectorAll('.fp-pane').forEach(pane => {
        const show = pane.id === `fp-pane-${target}`;
        pane.hidden = !show;
        if (!show) pane.classList.remove('active');
        else pane.classList.add('active');
      });
      /* lazy-load data when tab is first opened */
      if (target === 'students' && !allStudents.length) loadStudents();
      if (target === 'drivers'  && !allDrivers.length)  loadDrivers();
      if (target === 'routes')                           loadRoutes();
    });
  });

  /* Observe when the fleet_population panel becomes active */
  const observer = new MutationObserver(() => {
    const panel = document.getElementById('panel-fleet_population');
    if (panel && panel.classList.contains('active') && !allStudents.length) {
      loadStudents();
    }
  });
  const fp = document.getElementById('panel-fleet_population');
  if (fp) observer.observe(fp, { attributes: true, attributeFilter: ['class'] });

  /* Expose reload for external use */
  window.fpReload = { students: loadStudents, drivers: loadDrivers, routes: loadRoutes };

})();
