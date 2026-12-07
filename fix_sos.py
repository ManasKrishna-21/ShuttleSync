"""Patch driver.js — replace manual SOS confirm() with in-page modal."""
import re

path = "static/js/driver.js"
content = open(path, encoding="utf-8").read()

# Find the manual SOS button section and replace it
old_marker = '// \u2500\u2500 MANUAL SOS BUTTON \u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500'

idx = content.find(old_marker)
if idx == -1:
    print("ERROR: marker not found")
    exit(1)

# Keep everything before the marker
before = content[:idx]

new_section = r"""// \u2500\u2500 MANUAL SOS BUTTON \u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500
// Uses an in-page modal instead of the unreliable browser confirm()
document.getElementById("btn-manual-sos").addEventListener("click", function() {
  if (!state.routeActive || !state.busId) {
    alert("Start a route first before sending an SOS.");
    return;
  }
  document.getElementById("modal-sos").classList.remove("hidden");
});

document.getElementById("sos-modal-cancel").addEventListener("click", function() {
  document.getElementById("modal-sos").classList.add("hidden");
});

document.getElementById("sos-modal-confirm").addEventListener("click", async function() {
  var btn      = document.getElementById("sos-modal-confirm");
  var origText = btn.textContent;
  document.getElementById("modal-sos").classList.add("hidden");
  btn.disabled    = true;
  btn.textContent = "\u23f3 Sending\u2026";
  try {
    var data = await apiPost("/api/driver/manual_sos", { bus_id: state.busId });
    showSOSBanner("manual");
    if (!data.success) {
      console.warn("Manual SOS server note:", data.error);
    }
  } catch (err) {
    alert("Network error sending SOS: " + err.message);
  } finally {
    btn.disabled    = false;
    btn.textContent = origText;
  }
});

// Dismiss SOS modal when clicking the dark backdrop
document.getElementById("modal-sos").addEventListener("click", function(e) {
  if (e.target === document.getElementById("modal-sos")) {
    document.getElementById("modal-sos").classList.add("hidden");
  }
});
"""

content = before + new_section
open(path, "w", encoding="utf-8").write(content)
print("OK: driver.js patched successfully.")
