"use strict";
const MIN = 50, MAX = 150;
const $ = (id) => document.getElementById(id);
const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
const mix = (a, b, t) => a.map((x, i) => Math.round(x + (b[i] - x) * t));
const rgb = (c) => `rgb(${c.join(",")})`;

// healthy pink at >= 100, dull grey at 50
const PINK = [242, 160, 181], PINK_DARK = [201, 96, 126];
const GREY = [160, 156, 160], GREY_DARK = [100, 98, 104];

function render(size) {
  const t = clamp((size - MIN) / (100 - MIN), 0, 1);
  const root = document.documentElement.style;
  root.setProperty("--s", clamp(size / 100, 0.5, 1.5));
  root.setProperty("--brain", rgb(mix(GREY, PINK, t)));
  root.setProperty("--brain-dark", rgb(mix(GREY_DARK, PINK_DARK, t)));
  root.setProperty("--crack", clamp((80 - size) / 30, 0, 1));
  $("size").textContent = size.toFixed(1);
}

function sparkline(rows) {
  const svg = $("spark"), W = 300, H = 70;
  const y = (v) => H - ((clamp(v, MIN, MAX) - MIN) / (MAX - MIN)) * (H - 8) - 4;
  const step = rows.length > 1 ? W / (rows.length - 1) : 0;
  const pts = rows.map((r, i) => `${(i * step).toFixed(1)},${y(r.brain_size).toFixed(1)}`);
  const ns = "http://www.w3.org/2000/svg";
  svg.innerHTML = "";
  const base = document.createElementNS(ns, "line");
  Object.entries({ x1: 0, x2: W, y1: y(100), y2: y(100) }).forEach(([k, v]) => base.setAttribute(k, v));
  svg.append(base);
  if (pts.length > 1) {
    const p = document.createElementNS(ns, "path");
    p.setAttribute("class", "line");
    p.setAttribute("d", "M" + pts.join(" L"));
    svg.append(p);
  }
}

async function getJSON(url) {
  const r = await fetch(url, { credentials: "same-origin" });
  if (r.status === 401) { location.href = "/login"; throw new Error("unauthorized"); }
  if (!r.ok) throw new Error(url + " " + r.status);
  return r.json();
}

async function main() {
  const [brain, hist] = await Promise.all([getJSON("/api/brain"), getJSON("/api/history?days=30")]);
  let size = brain.size;
  // ?size=<50..150> works only when the server marks the page as DEV_MODE
  const override = new URLSearchParams(location.search).get("size");
  if (window.DEV_MODE && override !== null && !isNaN(+override)) size = clamp(+override, MIN, MAX);
  render(size);
  $("ex").textContent = brain.today.exercise_min;
  $("sc").textContent = Math.round(brain.today.scroll_min);
  const d = brain.today.delta_preview * 3;
  $("status").textContent = `today so far ${d >= 0 ? "+" : "−"}${Math.abs(d).toFixed(1)} (provisional)`;
  sparkline(hist);
}

main().catch((e) => { console.error(e); $("status").textContent = "could not load data"; });
