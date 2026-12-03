/* =========================================================
   driver.js — ShuttleSync Driver Interface
   Handles: login, GPS watchPosition, location POST, tabs,
            student boarding/exit, end-route confirm modal
========================================================= */
"use strict";

const API = "";  // Same origin

// ── State ─────────────────────────────────────────────────
let state = {
  driverId: null,
  busId: null,
  routeId: null,
  tripId: null,
  routeActive: false,
  students: [],
  stops: [],
  boarded: new Set(),    // student IDs currently boarded
  lastLat: null,
  lastLon: null,
  geoWatchId: null,
  locationQueue: [],       // offline queue
  sendTimer: null,
  // SOS audio loop
  audioStream:    null,   // MediaStream from getUserMedia
  audioLoopTimer: null,   // setInterval handle for the audio loop
  sosBannerTimer: null,   // setTimeout to hide SOS banner
};

// ── DOM refs ──────────────────────────────────────────────
const $ = id => document.getElementById(id);

const screens = {
  login: $("screen-login"),
  route: $("screen-route"),
};

// ── Utility ───────────────────────────────────────────────
function showScreen(name) {
  Object.values(screens).forEach(s => { s.classList.remove("active"); s.classList.add("hidden"); });
  screens[name].classList.remove("hidden");
  screens[name].classList.add("active");
}

function showError(el, msg) {
  el.textContent = msg;
  el.classList.remove("hidden");
}

async function apiPost(path, body) {
  const r = await fetch(API + path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  return r.json();
}

async function apiGet(path, params = {}) {
  const qs = new URLSearchParams(params).toString();
  const r = await fetch(API + path + (qs ? "?" + qs : ""));
  return r.json();
}

// ── LOGIN ─────────────────────────────────────────────────
$("login-form").addEventListener("submit", async e => {
  e.preventDefault();
  const code = $("inp-driver-id").value.trim().toUpperCase();
  const pw = $("inp-password").value;
  const errEl = $("login-error");
  errEl.classList.add("hidden");

  if (!code || !pw) { showError(errEl, "Please fill in both fields."); return; }

  try {
    const data = await apiPost("/api/driver/login", { driver_id: code, password: pw });
    if (!data.success) { showError(errEl, data.error || "Login failed."); return; }

    state.driverId = data.driver_id;
    state.busId = data.bus_id;
    state.routeId = data.route_id;

    $("driver-name-display").textContent = data.name;
    $("driver-avatar").textContent = data.name[0].toUpperCase();
    $("bus-display").textContent = `Bus ${data.bus_number}`;
    $("route-name-display").textContent = data.route_name;

    await loadStudents();
    await loadStops();
    showScreen("route");
  } catch (err) {
    showError(errEl, "Connection error. Is the server running?");
  }
});

// ── LOAD DATA ─────────────────────────────────────────────
async function loadStudents() {
  const data = await apiGet("/api/driver/students", { bus_id: state.busId });
  if (data.success) {
    state.students = data.students;
    renderStudents();
  }
}

async function loadStops() {
  const data = await apiGet("/api/student/route_stops", { bus_id: state.busId });
  if (data.success || data.stops) {
    state.stops = data.stops || [];
    renderStops();
  }
}

// ── START ROUTE ───────────────────────────────────────────
$("btn-start").addEventListener("click", async () => {
  try {
    const data = await apiPost("/api/driver/start_route", {
      driver_id: state.driverId,
      bus_id: state.busId,
      direction: "inbound",
    });
    if (data.success) {
      state.tripId = data.trip_id;
      state.routeActive = true;
      $("pre-trip-panel").classList.add("hidden");
      $("active-trip-panel").classList.remove("hidden");
      startGPS();
      startAudioMonitoring();  // ← start the audio loop
    }
  } catch (err) {
    alert("Failed to start route: " + err.message);
  }
});

// ── END ROUTE ─────────────────────────────────────────────
$("btn-end").addEventListener("click", () => {
  $("modal-end").classList.remove("hidden");
});
$("modal-cancel").addEventListener("click", () => {
  $("modal-end").classList.add("hidden");
});
$("modal-confirm").addEventListener("click", async () => {
  $("modal-end").classList.add("hidden");
  try {
    await apiPost("/api/driver/end_route", { bus_id: state.busId });
    stopGPS();
    stopAudioMonitoring();  // ← stop audio loop
    state.routeActive = false;
    state.tripId = null;
    state.boarded.clear();
    $("active-trip-panel").classList.add("hidden");
    $("pre-trip-panel").classList.remove("hidden");
    $("gps-dot").className = "gps-dot idle";
    $("gps-status-text").textContent = "GPS inactive";
    $("gps-coords").textContent = "";
    $("sos-banner").classList.add("hidden");
  } catch (err) {
    alert("Failed to end route: " + err.message);
  }
});

// ── GPS ───────────────────────────────────────────────────
function startGPS() {
  if (!("geolocation" in navigator)) {
    $("gps-dot").className = "gps-dot error";
    $("gps-status-text").textContent = "GPS not supported";
    return;
  }

  $("gps-dot").className = "gps-dot active";
  $("gps-status-text").textContent = "Acquiring GPS…";

  state.geoWatchId = navigator.geolocation.watchPosition(
    pos => {
      const { latitude: lat, longitude: lon, speed } = pos.coords;
      state.lastLat = lat;
      state.lastLon = lon;

      $("gps-coords").textContent = `${lat.toFixed(5)}, ${lon.toFixed(5)}`;
      $("gps-status-text").textContent = "GPS active";

      // Queue for batch send
      state.locationQueue.push({ lat, lon, speed_kmh: speed ? (speed * 3.6).toFixed(1) : 0 });
    },
    err => {
      $("gps-dot").className = "gps-dot error";
      $("gps-status-text").textContent = "GPS error: " + err.message;
    },
    { enableHighAccuracy: true, maximumAge: 5000, timeout: 15000 }
  );

  // Send every 45 s
  state.sendTimer = setInterval(flushLocationQueue, 45_000);
}

function stopGPS() {
  if (state.geoWatchId !== null) {
    navigator.geolocation.clearWatch(state.geoWatchId);
    state.geoWatchId = null;
  }
  clearInterval(state.sendTimer);
  state.sendTimer = null;
}

async function flushLocationQueue() {
  if (!state.routeActive || state.locationQueue.length === 0) return;
  const latest = state.locationQueue[state.locationQueue.length - 1];
  state.locationQueue = [];

  try {
    const data = await apiPost("/api/driver/update_location", {
      bus_id: state.busId,
      latitude: latest.lat,
      longitude: latest.lon,
      speed_kmh: latest.speed_kmh,
    });

    if (data.location_info) {
      const info = data.location_info;
      if (info.nearest_stop) {
        $("next-stop-name").textContent = info.nearest_stop.stop_name || "—";
        $("stops-remaining").textContent = info.stops_ahead ?? "—";
        updateStopHighlight(info.nearest_stop.stop_order);
      }
    }
  } catch {
    // Offline — keep in queue for next attempt
    state.locationQueue.push(latest);
    $("gps-dot").className = "gps-dot error";
    $("gps-status-text").textContent = "Offline — retrying…";
    setTimeout(() => {
      $("gps-dot").className = "gps-dot active";
      $("gps-status-text").textContent = "GPS active";
    }, 5000);
  }
}

// ── RENDER STOPS ──────────────────────────────────────────
function renderStops(currentOrder = 0) {
  const el = $("stops-list");
  if (!state.stops.length) { el.innerHTML = '<p class="list-empty">No stops loaded.</p>'; return; }

  el.innerHTML = state.stops.map(s => {
    let cls = "";
    if (s.stop_order < currentOrder) cls = "passed";
    if (s.stop_order === currentOrder) cls = "current";
    return `
      <div class="stop-item">
        <div class="stop-num ${cls}">${s.stop_order}</div>
        <div class="stop-name-text">${s.stop_name}</div>
      </div>`;
  }).join("");
}

function updateStopHighlight(order) {
  renderStops(order);
}

// ── RENDER STUDENTS ───────────────────────────────────────
function renderStudents(filter = "") {
  const el = $("students-list");
  const filtered = state.students.filter(s =>
    !filter || s.full_name.toLowerCase().includes(filter.toLowerCase())
  );
  if (!filtered.length) { el.innerHTML = '<p class="list-empty">No students found.</p>'; return; }

  el.innerHTML = filtered.map(s => {
    const on = state.boarded.has(s.id);
    return `
      <div class="student-item ${on ? "boarded" : ""}" id="stu-${s.id}">
        <div class="student-info">
          <div class="student-name">${s.full_name}</div>
          <div class="student-stop">Stop ${s.stop_order}: ${s.stop_name}</div>
        </div>
        ${state.routeActive
        ? (on
          ? `<button class="btn btn-sm btn-success" onclick="exitStudent(${s.id},${s.stop_id})">✓ Exit</button>`
          : `<button class="btn btn-sm btn-primary" onclick="boardStudent(${s.id},${s.stop_id})">Board</button>`)
        : ""}
      </div>`;
  }).join("");
}

$("student-search").addEventListener("input", e => renderStudents(e.target.value));

// ── BOARD / EXIT ──────────────────────────────────────────
window.boardStudent = async function (studentId, stopId) {
  if (!state.tripId) { alert("Start the route first!"); return; }
  const data = await apiPost("/api/driver/passenger_board", {
    bus_id: state.busId, student_id: studentId, stop_id: stopId,
  });
  if (data.success) {
    state.boarded.add(studentId);
    refreshPassengerCount();
    renderStudents($("student-search").value);
    renderOnboard();
  } else {
    alert(data.error);
  }
};

window.exitStudent = async function (studentId, stopId) {
  if (!state.tripId) return;
  const data = await apiPost("/api/driver/passenger_exit", {
    bus_id: state.busId, student_id: studentId, stop_id: stopId,
  });
  if (data.success) {
    state.boarded.delete(studentId);
    refreshPassengerCount();
    renderStudents($("student-search").value);
    renderOnboard();
  }
};

async function refreshPassengerCount() {
  const data = await apiGet("/api/driver/passengers", { bus_id: state.busId });
  if (data.success) {
    $("pax-count").textContent = data.count ?? 0;
  }
}

function renderOnboard() {
  const el = $("onboard-list");
  const onboard = state.students.filter(s => state.boarded.has(s.id));
  if (!onboard.length) { el.innerHTML = '<p class="list-empty">No passengers boarded yet.</p>'; return; }
  el.innerHTML = onboard.map(s => `
    <div class="passenger-item">
      <div>
        <div class="passenger-name">${s.full_name}</div>
        <div class="passenger-stop">Boarded at Stop ${s.stop_order}</div>
      </div>
      <button class="btn btn-sm btn-danger" onclick="exitStudent(${s.id},${s.stop_id})">Exit</button>
    </div>`).join("");
}

// ── TABS ──────────────────────────────────────────────────
document.querySelectorAll(".tab").forEach(tab => {
  tab.addEventListener("click", () => {
    document.querySelectorAll(".tab").forEach(t => t.classList.remove("active"));
    document.querySelectorAll(".tab-panel").forEach(p => { p.classList.remove("active"); p.classList.add("hidden"); });
    tab.classList.add("active");
    const panel = $("panel-" + tab.dataset.tab);
    panel.classList.remove("hidden");
    panel.classList.add("active");
  });
});

// ── LOGOUT ────────────────────────────────────────────────
$("btn-logout").addEventListener("click", () => {
  stopGPS();
  stopAudioMonitoring();
  Object.assign(state, {
    driverId: null, busId: null, routeId: null, tripId: null,
    routeActive: false, students: [], stops: [], boarded: new Set()
  });
  showScreen("login");
});

// ── AUDIO MONITORING (SOS) ────────────────────────────────────────────
const AUDIO_CYCLE_MS   = 6000;   // 6 s between cycles
const RECORD_DURATION  = 5000;   // 5 s recording per cycle

async function startAudioMonitoring() {
  if (state.audioStream) return;  // already running

  // Request microphone permission
  try {
    state.audioStream = await navigator.mediaDevices.getUserMedia({ audio: true, video: false });
  } catch (err) {
    console.warn("Microphone permission denied:", err.message);
    $("mic-status-text").textContent = "Mic unavailable: " + err.message;
    return;
  }

  $("mic-status-bar").classList.add("active");
  $("mic-status-text").textContent = "Audio monitoring active";

  // Run the first cycle immediately then every AUDIO_CYCLE_MS
  runAudioCycle();
  state.audioLoopTimer = setInterval(runAudioCycle, AUDIO_CYCLE_MS);
}

function stopAudioMonitoring() {
  clearInterval(state.audioLoopTimer);
  state.audioLoopTimer = null;

  if (state.audioStream) {
    state.audioStream.getTracks().forEach(t => t.stop());
    state.audioStream = null;
  }

  $("mic-status-bar").classList.remove("active");
  $("mic-status-text").textContent = "Audio monitoring inactive";
}

function encodeWAV(samples, sampleRate) {
  const buffer = new ArrayBuffer(44 + samples.length * 2);
  const view = new DataView(buffer);
  
  const writeString = (v, offset, string) => {
    for (let i = 0; i < string.length; i++) v.setUint8(offset + i, string.charCodeAt(i));
  };

  writeString(view, 0, 'RIFF');
  view.setUint32(4, 36 + samples.length * 2, true);
  writeString(view, 8, 'WAVE');
  writeString(view, 12, 'fmt ');
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true); // PCM format
  view.setUint16(22, 1, true); // Mono
  view.setUint32(24, sampleRate, true);
  view.setUint32(28, sampleRate * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  writeString(view, 36, 'data');
  view.setUint32(40, samples.length * 2, true);

  // PCM data
  let offset = 44;
  for (let i = 0; i < samples.length; i++, offset += 2) {
      let s = Math.max(-1, Math.min(1, samples[i]));
      view.setInt16(offset, s < 0 ? s * 0x8000 : s * 0x7FFF, true);
  }

  return new Blob([view], { type: 'audio/wav' });
}

function runAudioCycle() {
  if (!state.routeActive || !state.audioStream || !state.busId) return;

  const audioCtx = new (window.AudioContext || window.webkitAudioContext)();
  const source = audioCtx.createMediaStreamSource(state.audioStream);
  const processor = audioCtx.createScriptProcessor(4096, 1, 1);
  const pcmChunks = [];

  processor.onaudioprocess = e => {
    pcmChunks.push(new Float32Array(e.inputBuffer.getChannelData(0)));
  };

  source.connect(processor);
  processor.connect(audioCtx.destination);

  setTimeout(async () => {
    source.disconnect();
    processor.disconnect();
    
    let length = 0;
    for (let c of pcmChunks) length += c.length;
    const flat = new Float32Array(length);
    let offset = 0;
    for (let c of pcmChunks) {
       flat.set(c, offset);
       offset += c.length;
    }
    
    const wavBlob = encodeWAV(flat, audioCtx.sampleRate);
    await sendAudioCheck(wavBlob);
    audioCtx.close();
  }, RECORD_DURATION);
}

async function sendAudioCheck(blob) {
  if (!state.routeActive) return; // Prevent sending if route ended while recording
  const form = new FormData();
  form.append("bus_id", state.busId);
  form.append("audio",  blob, "audio.wav");

  try {
    const r    = await fetch("/api/driver/audio_check", { method: "POST", body: form });
    const data = await r.json();

    if (data.is_emergency) {
      showSOSBanner(data.alert_type);
    }
  } catch (err) {
    console.warn("Audio check failed:", err.message);
  }
}

function showSOSBanner(alertType) {
  const typeLabels = {
    crash:       "Crash / Impact Detected",
    glass_break: "Glass Break Detected",
    scream:      "Distress Sound Detected",
    manual:      "Manual SOS Activated",
  };
  const label = typeLabels[alertType] || "Emergency Detected";
  $("sos-banner-msg").textContent = `🚨 SOS Sent — ${label}`;
  $("sos-banner").classList.remove("hidden");

  // Auto-dismiss after 30 s
  clearTimeout(state.sosBannerTimer);
  state.sosBannerTimer = setTimeout(() => {
    $("sos-banner").classList.add("hidden");
  }, 30_000);
}

// ── MANUAL SOS BUTTON ─────────────────────────────────────────────────
$("btn-manual-sos").addEventListener("click", async () => {
  if (!state.busId) { alert("No active bus."); return; }

  const confirmed = confirm("🚨 Send EMERGENCY SOS?\n\nThis will immediately alert the admin and notify students on your route.\n\nOnly confirm if there is a real emergency.");
  if (!confirmed) return;

  try {
    const data = await apiPost("/api/driver/manual_sos", { bus_id: state.busId });
    if (data.success) {
      showSOSBanner("manual");
    } else {
      alert(data.error || "SOS could not be sent.");
    }
  } catch (err) {
    alert("Connection error sending SOS: " + err.message);
  }
});



