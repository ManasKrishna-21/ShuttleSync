/* =========================================================
   student.js — ShuttleSync Student Dashboard
   Map: Leaflet.js + OpenStreetMap (no API key required)
   Handles: login, live bus tracking, ETA, 90s polling,
            approach notification
========================================================= */
"use strict";

const API = "";

// ── State ─────────────────────────────────────────────────
let state = {
  studentId:  null,
  busId:      null,
  routeId:    null,
  stopOrder:  null,
  stopId:     null,
  stopLat:    null,
  stopLon:    null,
  map:        null,
  busMarker:  null,
  routeLine:  null,
  stopMarkers:[],
  stops:      [],
  pollTimer:  null,
  countdownTimer: null,
  pollInterval: 90,
  nextPollIn:   90,
  notifiedApproach: false,
  prevBusPos: null,
  emergencyShown: false,  // prevent repeated modal per session
};

const $ = id => document.getElementById(id);

// ── Screens ───────────────────────────────────────────────
function showScreen(name) {
  document.querySelectorAll(".screen").forEach(s => {
    s.classList.remove("active");
    s.classList.add("hidden");
  });
  const el = $("screen-" + name);
  el.classList.remove("hidden");
  el.classList.add("active");
}

// ── API helpers ───────────────────────────────────────────
async function apiPost(path, body) {
  const r = await fetch(API + path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  return r.json();
}

async function apiGet(path, params = {}) {
  const qs = new URLSearchParams(
    Object.fromEntries(Object.entries(params).filter(([, v]) => v != null))
  ).toString();
  const r = await fetch(API + path + (qs ? "?" + qs : ""));
  return r.json();
}

function fmtEta(val) {
  if (val == null) return "—";
  if (val === 0)   return "Arrived";
  const m = Math.round(val);
  return m < 60 ? `${m} min` : `${Math.floor(m / 60)}h ${m % 60}m`;
}

function fmtTime(iso) {
  if (!iso) return "—";
  try { return new Date(iso).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }); }
  catch { return iso; }
}

// ── LOGIN ─────────────────────────────────────────────────
$("login-form").addEventListener("submit", async e => {
  e.preventDefault();
  const code  = $("inp-student-id").value.trim().toUpperCase();
  const pw    = $("inp-password").value;
  const errEl = $("login-error");
  errEl.classList.add("hidden");

  try {
    const data = await apiPost("/api/student/login", { student_id: code, password: pw });
    if (!data.success) {
      errEl.textContent = data.error || "Login failed.";
      errEl.classList.remove("hidden");
      return;
    }

    state.studentId = data.student_id;
    state.busId     = data.bus_id;
    state.routeId   = data.route_id;
    state.stopOrder = data.stop_order;
    state.stopId    = data.stop_id;
    state.stopLat   = data.stop_lat;
    state.stopLon   = data.stop_lon;

    $("sb-student-name").textContent = data.name;
    $("sb-bus-number").textContent   = data.bus_number;
    $("sb-route-name").textContent   = data.route_name;
    $("sb-stop-name").textContent    = data.stop_name;

    showScreen("dashboard");
    await loadStops();
    initStudentMap();
    startPolling();
  } catch (err) {
    errEl.textContent = "Connection error — is the server running?";
    errEl.classList.remove("hidden");
  }
});

// ── LOAD STOPS ────────────────────────────────────────────
async function loadStops() {
  const data = await apiGet("/api/student/route_stops", { route_id: state.routeId });
  if (data.success) {
    state.stops = data.stops;
    renderSidebarStops();
  }
}

function renderSidebarStops() {
  const el = $("route-stops-list");
  el.innerHTML = state.stops.map(s => {
    const isMine    = s.stop_order === state.stopOrder;
    const isCollege = s.stop_order === state.stops.length;
    return `
      <div class="stop-row">
        <div class="stop-pip ${isMine ? "my-stop" : isCollege ? "college" : ""}"></div>
        <div class="stop-row-name">${s.stop_name}</div>
        ${isMine    ? '<span class="stop-row-badge mine">Your stop</span>'                        : ""}
        ${isCollege ? '<span class="stop-row-badge" style="background:#1a7f37">College</span>'   : ""}
      </div>`;
  }).join("");
}

// ── LEAFLET MAP ───────────────────────────────────────────
window.initStudentMap = async function() {
  if (state.map) return;
  const center = state.stops.length
    ? [state.stops[0].latitude, state.stops[0].longitude]
    : [10.7441, 76.4340];

  // Create Leaflet Map
  state.map = L.map('map', { zoomControl: false }).setView(center, 12);

  L.control.zoom({ position: 'bottomright' }).addTo(state.map);

  // OpenStreetMap tiles
  L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
    maxZoom: 19,
    attribution: '© OpenStreetMap contributors'
  }).addTo(state.map);

  // ── Direct route polyline from stops ──
  if (state.stops.length > 1) {
    const routeLatLngs = state.stops.map(s => [s.latitude, s.longitude]);
    state.routeLine = L.polyline(routeLatLngs, {
      color: "#2563eb",
      weight: 4,
      opacity: 0.82,
      lineJoin: "round",
      lineCap: "round"
    }).addTo(state.map);
    // Fit to the full road route bounds
    state.map.fitBounds(state.routeLine.getBounds(), { padding: [28, 28] });
  }

  // ── Small circular stop markers (L.circleMarker — fixed pixel size) ──
  state.stops.forEach(s => {
    const isMine    = s.stop_order === state.stopOrder;
    const isCollege = s.stop_order === state.stops.length;

    // Color scheme: royal blue = my stop, black = college, grey = regular
    const fillColor  = isMine ? "#2563eb" : isCollege ? "#000000" : "#6b7280";
    const borderColor = isMine ? "#ffffff"  : isCollege ? "#ffffff"  : "#ffffff";
    const radius     = isMine || isCollege ? 7 : 5;
    const weight     = isMine || isCollege ? 2.5 : 1.5;

    const marker = L.circleMarker([s.latitude, s.longitude], {
      radius,
      color:       borderColor,
      weight,
      fillColor,
      fillOpacity: 1.0,
      opacity:     1.0
    }).addTo(state.map);

    let popupText = `<b>${s.stop_name}</b><br>Stop ${s.stop_order}`;
    if (isMine)    popupText += `<br><span style='color:#2563eb;font-weight:600'>Your boarding stop</span>`;
    if (isCollege) popupText += `<br><span style='color:#000000;font-weight:600'>Destination</span>`;

    marker.bindPopup(popupText);
    state.stopMarkers.push(marker);
  });

  // ── Bus marker ──
  const busIcon = L.divIcon({
    html: '<div style="font-size:24px;filter:drop-shadow(0 1px 2px rgba(0,0,0,.5))">🚌</div>',
    className: 'custom-bus-icon',
    iconSize: [30, 30],
    iconAnchor: [15, 15]
  });
  state.busMarker = L.marker(center, { icon: busIcon });
  // Added to map only once real location arrives

  // FAB — center on bus
  $("fab-center").addEventListener("click", () => {
    if (state.prevBusPos) state.map.setView(state.prevBusPos, 14);
  });

  // First poll immediately
  fetchUpdate();
};

// ── POLLING ───────────────────────────────────────────────
function startPolling() {
  state.pollTimer     = setInterval(fetchUpdate, state.pollInterval * 1000);
  state.countdownTimer = setInterval(tickCountdown, 1000);
  state.nextPollIn    = state.pollInterval;
}

function tickCountdown() {
  state.nextPollIn = Math.max(0, state.nextPollIn - 1);
  $("poll-countdown").textContent = `Updates in ${state.nextPollIn}s`;
}

function resetCountdown() { state.nextPollIn = state.pollInterval; }

// ── FETCH UPDATE ──────────────────────────────────────────
async function fetchUpdate() {
  resetCountdown();
  try {
    const [locData, statusData] = await Promise.all([
      apiGet("/api/student/bus_location", { bus_id: state.busId }),
      apiGet("/api/student/trip_status",  { bus_id: state.busId }),
    ]);

    updateStatusBanner(statusData);

    // ── Check emergency status ───────────────────────────────────────────
    if (statusData && statusData.emergency_status && !state.emergencyShown) {
      state.emergencyShown = true;
      const lat = locData.location ? Number(locData.location.latitude)  : null;
      const lon = locData.location ? Number(locData.location.longitude) : null;
      showEmergencyModal(lat, lon);
    } else if (statusData && !statusData.emergency_status) {
      // Clear emergency flag if resolved
      state.emergencyShown = false;
      $("emergency-modal").classList.add("hidden");
    }

    if (locData.success && locData.location) {
      const loc = locData.location;
      $("sb-last-update").textContent = fmtTime(loc.timestamp);
      moveBusMarker(Number(loc.latitude), Number(loc.longitude));
    }

      const etaData = await apiGet("/api/student/eta", {
      bus_id:     state.busId,
      stop_order: state.stopOrder,
      route_id:   state.routeId,
    });
    
    if (etaData.success) {
      const stopEta = etaData.eta_to_stop;
      
      $("gm-route-name").textContent = `via ${$("sb-route-name").textContent}`;

      if (stopEta) {
        $("gm-eta-time").textContent = fmtEta(stopEta.eta_minutes);
        $("gm-distance").textContent = `${stopEta.distance_km || "—"} km`;
      } else {
        $("gm-eta-time").textContent = "—";
        $("gm-distance").textContent = "—";
      }

      if (etaData.is_scheduled) {
        $("gm-traffic-status").textContent = "Scheduled time, no current traffic data";
        $("gm-traffic-status").style.color = "#70757a";
        $("gm-eta-time").style.color = "#1f1f1f"; // Default color instead of green for scheduled
      } else {
        $("gm-traffic-status").textContent = "Live ETA, actual conditions";
        $("gm-traffic-status").style.color = "#137333";
        $("gm-eta-time").style.color = "#137333";
        checkApproachNotification(stopEta);
      }
    } else {
      $("gm-route-name").textContent = "via —";
      $("gm-eta-time").textContent = "—";
      $("gm-distance").textContent = "—";
      $("gm-traffic-status").textContent = "—";
    }
  } catch (err) {
    console.error("Poll failed:", err);
  }
}

// ── BUS MARKER MOVE ───────────────────────────────────────
function moveBusMarker(lat, lng) {
  if (!state.map) return;
  const newPos = [lat, lng];

  if (!state.map.hasLayer(state.busMarker)) {
    state.busMarker.setLatLng(newPos);
    state.busMarker.addTo(state.map);
  } else {
    // Smooth pan animation
    animateMarker(state.busMarker, state.prevBusPos || newPos, newPos);
  }
  state.prevBusPos = newPos;
}

function animateMarker(marker, from, to) {
  const steps = 20;
  let step = 0;
  const dlat = (to[0] - from[0]) / steps;
  const dlng = (to[1] - from[1]) / steps;
  const t = setInterval(() => {
    step++;
    marker.setLatLng([from[0] + dlat * step, from[1] + dlng * step]);
    if (step >= steps) clearInterval(t);
  }, 50);
}

// ── STATUS BANNER ──────────────────────────────────────────
function updateStatusBanner(statusData) {
  const banner = $("status-banner");
  const text   = $("status-text");
  banner.className = "status-banner";

  if (!statusData || !statusData.success) {
    banner.classList.add("error");
    text.textContent = "Cannot reach server";
    return;
  }
  if (statusData.active) {
    text.textContent = "En Route — Bus is active";
  } else {
    banner.classList.add("inactive");
    text.textContent = statusData.status === "completed" ? "Trip completed" : "Bus not started yet";
  }
}

// ── APPROACH NOTIFICATION ──────────────────────────────────
function checkApproachNotification(stopEta) {
  if (!stopEta || state.notifiedApproach) return;
  const eta = stopEta.eta_minutes;
  if (eta != null && eta <= 5 && !stopEta.already_passed) {
    state.notifiedApproach = true;
    triggerNotification("Bus approaching!", `Arrives at your stop in ~${Math.round(eta)} min. Get ready!`);
  }
  if (stopEta.already_passed) state.notifiedApproach = false;
}

function triggerNotification(title, body) {
  if (!("Notification" in window)) return;
  if (Notification.permission === "granted") {
    new Notification(title, { body });
  } else if (Notification.permission !== "denied") {
    Notification.requestPermission().then(p => {
      if (p === "granted") new Notification(title, { body });
    });
  }
}

// ── EMERGENCY MODAL ────────────────────────────────────────────────────────
function showEmergencyModal(lat, lon) {
  // Update map link to OpenStreetMap with bus coords
  const mapLink = $("emergency-map-link");
  if (lat && lon) {
    mapLink.href = `https://www.openstreetmap.org/?mlat=${lat}&mlon=${lon}&zoom=16`;
    mapLink.textContent = `View on Map (${lat.toFixed(4)}, ${lon.toFixed(4)})`;
    $("emergency-location-row").classList.remove("hidden");
  } else {
    $("emergency-location-row").classList.add("hidden");
  }

  $("emergency-modal").classList.remove("hidden");

  // Browser push notification
  triggerNotification(
    "⚠️ Emergency Alert",
    "An incident may have been detected on your bus. Check the ShuttleSync app."
  );
}

$("btn-dismiss-emergency").addEventListener("click", () => {
  $("emergency-modal").classList.add("hidden");
});

// ── LOGOUT ────────────────────────────────────────────────
$("btn-logout").addEventListener("click", () => {
  clearInterval(state.pollTimer);
  clearInterval(state.countdownTimer);
  if (state.map) {
    if (state.map.hasLayer(state.busMarker)) state.map.removeLayer(state.busMarker);
    if(state.routeLine && state.map.hasLayer(state.routeLine)) state.map.removeLayer(state.routeLine);
    state.stopMarkers.forEach(m => {
        if (state.map.hasLayer(m)) state.map.removeLayer(m);
    });
    state.map.remove(); // Destroys the Leaflet map instance
    state.map = null; 
  }
  Object.assign(state, {
    studentId: null, busId: null, routeId: null,
    busMarker: null, routeLine: null, stopMarkers: [],
    stops: [], prevBusPos: null, notifiedApproach: false,
  });
  showScreen("login");
});
