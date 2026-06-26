"use strict";

const $ = (sel) => document.querySelector(sel);
const SVG_NS = "http://www.w3.org/2000/svg";
const POINT_LABELS = ["center", "min tick", "max tick"];
const POINT_COLORS = ["#36c2a8", "#e0a341", "#5aa0e0"];

// --- tabs -----------------------------------------------------------------

document.querySelectorAll(".tab").forEach((btn) => {
  btn.addEventListener("click", () => selectTab(btn.dataset.tab));
});

function selectTab(name) {
  document.querySelectorAll(".tab").forEach((b) =>
    b.classList.toggle("active", b.dataset.tab === name)
  );
  document.querySelectorAll(".panel").forEach((p) =>
    p.classList.toggle("active", p.id === name)
  );
  if (name === "live") startLiveFeed();
  if (name === "calibrate") startCalFeed();
  if (name === "config") loadConfig();
}

// --- live feed + reading polling -----------------------------------------

function startLiveFeed() {
  const img = $("#live-feed");
  // cache-bust so switching tabs reconnects the MJPEG stream
  img.src = `/api/stream?overlay=1&t=${Date.now()}`;
}

async function pollReading() {
  try {
    const r = await fetch("/api/reading");
    if (!r.ok) return;
    const d = await r.json();
    $("#value").textContent = d.value == null ? "--" : d.value.toFixed(2);
    $("#confidence").textContent =
      d.confidence == null ? "confidence --" : `confidence ${d.confidence.toFixed(2)}`;
    const stale = $("#stale");
    stale.textContent = d.stale ? "stale" : "live";
    stale.className = d.stale ? "stale" : "ok";
  } catch (_) {
    /* transient; keep polling */
  }
}

async function pollHealth() {
  try {
    const r = await fetch("/api/health");
    if (!r.ok) return;
    const d = await r.json();
    const cam = d.camera_open ? "camera ok" : "no camera";
    const cfg = d.config_loaded ? "" : " · uncalibrated";
    $("#health").textContent = `${cam} · ${d.fps.toFixed(1)} fps${cfg}`;
  } catch (_) {
    $("#health").textContent = "server unreachable";
  }
}

// --- calibration ----------------------------------------------------------

let calPoints = [];

function startCalFeed() {
  const img = $("#cal-feed");
  img.src = `/api/stream?overlay=0&t=${Date.now()}`;
}

$("#cal-feed").addEventListener("click", (e) => {
  if (calPoints.length >= 3) return;
  const img = $("#cal-feed");
  if (!img.naturalWidth) return;
  const rect = img.getBoundingClientRect();
  const x = Math.round(((e.clientX - rect.left) * img.naturalWidth) / rect.width);
  const y = Math.round(((e.clientY - rect.top) * img.naturalHeight) / rect.height);
  calPoints.push([x, y]);
  renderCalPoints();
});

$("#cal-reset").addEventListener("click", () => {
  calPoints = [];
  renderCalPoints();
});

function renderCalPoints() {
  const img = $("#cal-feed");
  const svg = $("#cal-overlay");
  svg.setAttribute("viewBox", `0 0 ${img.naturalWidth || 1} ${img.naturalHeight || 1}`);
  svg.setAttribute("preserveAspectRatio", "none");
  svg.replaceChildren();
  calPoints.forEach(([x, y], i) => {
    const dot = document.createElementNS(SVG_NS, "circle");
    dot.setAttribute("cx", x);
    dot.setAttribute("cy", y);
    dot.setAttribute("r", 6);
    dot.setAttribute("fill", POINT_COLORS[i]);
    svg.appendChild(dot);
    const text = document.createElementNS(SVG_NS, "text");
    text.setAttribute("x", x + 10);
    text.setAttribute("y", y - 8);
    text.setAttribute("fill", POINT_COLORS[i]);
    text.setAttribute("font-size", "16");
    text.textContent = POINT_LABELS[i];
    svg.appendChild(text);
  });

  const summary = calPoints.length
    ? calPoints.map((p, i) => `${POINT_LABELS[i]}=(${p[0]},${p[1]})`).join("  ")
    : "no points yet";
  $("#cal-points").textContent = summary;
  $("#cal-submit").disabled = calPoints.length !== 3;
}

$("#cal-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  if (calPoints.length !== 3) return;
  const f = e.target;
  const innerRaw = f.inner_radius.value.trim();
  const payload = {
    center: calPoints[0],
    min_tick: calPoints[1],
    max_tick: calPoints[2],
    min_value: parseFloat(f.min_value.value),
    max_value: parseFloat(f.max_value.value),
    inner_radius: innerRaw === "" ? null : parseInt(innerRaw, 10),
    sweep_clockwise: f.sweep_clockwise.checked,
    needle_polarity: f.needle_polarity.value,
    device_index: parseInt(f.device_index.value, 10),
    smoothing_window: parseInt(f.smoothing_window.value, 10),
  };
  const status = $("#cal-status");
  try {
    const r = await fetch("/api/calibrate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!r.ok) {
      status.className = "status err";
      status.textContent = `calibration failed (${r.status})`;
      return;
    }
    status.className = "status ok";
    status.textContent = "saved — switching to live preview";
    calPoints = [];
    renderCalPoints();
    selectTab("live");
  } catch (err) {
    status.className = "status err";
    status.textContent = `error: ${err}`;
  }
});

// --- config form ----------------------------------------------------------

const CFG_FIELDS = [
  "radius", "inner_radius", "min_angle", "max_angle",
  "min_value", "max_value", "device_index", "smoothing_window",
];

async function loadConfig() {
  const status = $("#cfg-status");
  try {
    const r = await fetch("/api/config");
    if (r.status === 404) {
      status.className = "status";
      status.textContent = "not calibrated yet — use the Calibrate tab first.";
      return;
    }
    const d = await r.json();
    const f = $("#cfg-form");
    f.center_x.value = d.center[0];
    f.center_y.value = d.center[1];
    CFG_FIELDS.forEach((k) => (f[k].value = d[k]));
    f.sweep_clockwise.checked = d.sweep_clockwise;
    f.needle_polarity.value = d.needle_polarity;
    status.className = "status";
    status.textContent = "";
  } catch (err) {
    status.className = "status err";
    status.textContent = `error: ${err}`;
  }
}

$("#cfg-reload").addEventListener("click", loadConfig);

$("#cfg-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const f = e.target;
  const payload = {
    center: [parseInt(f.center_x.value, 10), parseInt(f.center_y.value, 10)],
    sweep_clockwise: f.sweep_clockwise.checked,
    needle_polarity: f.needle_polarity.value,
  };
  CFG_FIELDS.forEach((k) => {
    const v = f[k].value.trim();
    if (v !== "") payload[k] = k.includes("angle") || k.includes("value")
      ? parseFloat(v) : parseInt(v, 10);
  });
  const status = $("#cfg-status");
  try {
    const r = await fetch("/api/config", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!r.ok) {
      status.className = "status err";
      status.textContent = `save failed (${r.status})`;
      return;
    }
    status.className = "status ok";
    status.textContent = "saved";
  } catch (err) {
    status.className = "status err";
    status.textContent = `error: ${err}`;
  }
});

// --- boot -----------------------------------------------------------------

startLiveFeed();
setInterval(pollReading, 500);
setInterval(pollHealth, 2000);
pollReading();
pollHealth();
