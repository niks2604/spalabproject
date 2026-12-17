// ---- UI: controls, readouts, two stacked SVG charts on a shared time axis ----
const BLUE = "#257de0", ORANGE = "#f47230", INK = "#191919", INK2 = "#666", GRID = "#e6e6e6", DEBT = "#d62f3f";
const OVERLAY_COL = ["#7b8794", "#2a9d8f", "#9a6fb0"];
const $ = (id) => document.getElementById(id);
const DEFAULTS = { window_min: 10, burst_mult: 5, burst_len_s: 120, burst_shape: "step", capacity_mult: 3,
  shedding: "random", recovery: "resume", tau: 0.05, sla_s: 2, seed: 42 };
const CONTROLS = [
  ["window_min", "Window length", "range", 1, 30, 1, v => v + " min"],
  ["burst_mult", "Burst magnitude", "range", 2, 10, 0.5, v => v + "x"],
  ["burst_len_s", "Burst duration", "range", 30, 300, 30, v => (v >= 60 ? (v / 60) + " min" : v + " s")],
  ["burst_shape", "Burst shape", "select", ["step", "spike", "sawtooth", "ramp"]],
  ["capacity_mult", "Capacity headroom", "range", 1.2, 4, 0.1, v => (+v).toFixed(1) + "x"],
  ["shedding", "Shedding strategy", "select", ["backpressure", "random", "reweight", "ratelimit", "value"]],
  ["recovery", "Recovery strategy", "select", ["resume", "hold", "repair", "rebuild"]],
  ["tau", "Tolerance tau", "select", [0.01, 0.05, 0.1], v => Math.round(v * 100) + "%"],
  ["sla_s", "SLA (p95 latency)", "range", 1, 5, 0.5, v => (+v).toFixed(1) + " s"],
  ["seed", "Random seed", "select", [42, 43, 44, 45, 46]],
];
let state = { ...DEFAULTS }, overlays = [], showMeasured = false, note = "", activePreset = null;

function buildControls() {
  const box = $("controls"); box.innerHTML = "";
  for (const [key, label, kind, a, b, c, fmt] of CONTROLS) {
    const lab = document.createElement("label");
    const val = document.createElement("span"); lab.append(label, val);
    let el;
    if (kind === "range") { el = document.createElement("input"); el.type = "range"; el.min = a; el.max = b; el.step = c; }
    else { el = document.createElement("select"); for (const o of a) { const op = document.createElement("option"); op.value = o; op.textContent = (b ? b(o) : o); el.append(op); } }
    el.id = "c_" + key; el.dataset.key = key; el.dataset.fmt = kind === "range" ? "1" : "";
    el.addEventListener("input", () => { state[key] = isNaN(+el.value) || key === "burst_shape" || key === "shedding" || key === "recovery" ? el.value : +el.value; activePreset = null; overlays = []; note = ""; refresh(); });
    lab.append(el); box.append(lab); el._val = val; el._fmt = fmt;
  }
}
function syncControls() {
  for (const [key, , kind, , , , fmt] of CONTROLS) {
    const el = $("c_" + key); el.value = state[key];
    if (kind === "range") el._val.textContent = fmt(state[key]);
  }
}

const toCfg = (s) => ({ window_min: s.window_min, burst_mult: s.burst_mult, burst_len_min: s.burst_len_s / 60, burst_shape: s.burst_shape,
  capacity_mult: s.capacity_mult, shedding: s.shedding, recovery: s.recovery, tau: s.tau, sla_s: s.sla_s, seed: s.seed });
const fmtS = (v) => v === null ? "never" : (Math.round(v) + " s");
const fmtDur = (v) => v === null ? "never" : (v >= 120 ? (v / 60).toFixed(v % 60 ? 1 : 0) + " min" : Math.round(v) + " s");

function niceTicks(lo, hi, n) {   // minutes
  const span = hi - lo, raw = span / n, steps = [1, 2, 5, 10, 15, 30];
  const step = steps.find(s => s >= raw) || 60, out = [];
  for (let t = Math.ceil(lo / step) * step; t <= hi; t += step) out.push(t);
  return out;
}

function draw(r, ovr, measured) {
  const svg = $("chart"), VW = 960, L = 62, R = 18;
  const P1 = { y0: 34, y1: 230 }, P2 = { y0: 290, y1: 500 };       // latency panel, error panel
  const b1 = r.burst_end, lenS = r.burst_end - r.burst_start, W = r.cfg.window_min * 60;
  const xmin = -(lenS + 360), xmax = Math.max(W + 600, (r.T_acc ?? W) + 420, ...ovr.map(o => Math.max(o.cfg.window_min * 60 + 600, (o.T_acc ?? 0) + 420)));
  const X = (s) => L + (s - xmin) / (xmax - xmin) * (VW - L - R);
  const inView = (s) => s >= xmin && s <= xmax;

  // latency series (per second) and error series (per window end), relative to burst end
  const lat = []; for (let i = 0; i < r.p95.length; i++) { const s = i - b1; if (inView(s)) lat.push([s, r.p95[i]]); }
  const err = []; for (let j = 0; j < r.err.length; j++) { const s = r.err_t[j] - b1; if (inView(s)) err.push([s, r.err[j]]); }
  const latMax = Math.max(r.cfg.sla_s * 2.2, ...lat.map(d => d[1])) * 1.08;
  const errMax = Math.max(r.cfg.tau * 2.5, r.peak_err, ...ovr.map(o => o.peak_err), ...(measured ? measured.map(d => d[1]) : [0])) * 1.12;
  const Y1 = (v) => P1.y1 - v / latMax * (P1.y1 - P1.y0), Y2 = (v) => P2.y1 - v / errMax * (P2.y1 - P2.y0);
  const path = (pts, Y, step) => pts.map(([s, v], i) => (i ? (step ? "H" + X(s).toFixed(1) + "V" : "L") : "M") + (step ? Y(v).toFixed(1) : X(s).toFixed(1) + " " + Y(v).toFixed(1))).join("");
  const stepPath = (pts, Y) => { let d = ""; pts.forEach(([s, v], i) => { d += (i ? "L" : "M") + X(s).toFixed(1) + " " + Y(v).toFixed(1); }); return d; };

  let h = "";
  const tx = X(0), burstX0 = X(-lenS);
  // accuracy-debt band across BOTH panels: from latency recovery to accuracy recovery
  const dStart = r.T_perf ?? 0, dEnd = r.T_acc ?? xmax, debt = (r.T_acc !== null && r.T_perf !== null) ? r.T_acc - r.T_perf : null;
  if (r.T_perf !== null) {
    h += `<rect x="${X(dStart)}" y="${P1.y0}" width="${Math.max(0, X(dEnd) - X(dStart))}" height="${P2.y1 - P1.y0}" fill="${DEBT}" opacity=".16"/>`;
    h += `<line x1="${X(dStart)}" x2="${X(dStart)}" y1="${P1.y0}" y2="${P2.y1}" stroke="${DEBT}" stroke-width="1.6" stroke-dasharray="4 3"/>`;
    if (r.T_acc !== null) h += `<line x1="${X(dEnd)}" x2="${X(dEnd)}" y1="${P1.y0}" y2="${P2.y1}" stroke="${DEBT}" stroke-width="1.6" stroke-dasharray="4 3"/>`;
  }
  // burst shading + panel frames, grid, axes
  for (const P of [P1, P2]) {
    h += `<rect x="${burstX0}" y="${P.y0}" width="${tx - burstX0}" height="${P.y1 - P.y0}" fill="#f47230" opacity=".13"/>`;
    h += `<line x1="${L}" x2="${VW - R}" y1="${P.y1}" y2="${P.y1}" stroke="${INK2}"/><line x1="${L}" x2="${L}" y1="${P.y0}" y2="${P.y1}" stroke="${INK2}"/>`;
  }
  for (const t of niceTicks(xmin / 60, xmax / 60, 9)) {
    const x = X(t * 60);
    h += `<line x1="${x}" x2="${x}" y1="${P1.y0}" y2="${P2.y1}" stroke="${GRID}"/>`;
    h += `<text x="${x}" y="${P2.y1 + 16}" font-size="11" fill="${INK2}" text-anchor="middle">${t}</text>`;
  }
  h += `<text x="${(L + VW - R) / 2}" y="${P2.y1 + 34}" font-size="12" fill="${INK2}" text-anchor="middle">minutes after burst end</text>`;
  h += `<text x="${(burstX0 + tx) / 2}" y="${P1.y0 - 6}" font-size="11" fill="${ORANGE}" text-anchor="middle" font-weight="600">burst</text>`;
  const yt = (lo, hi, Y, fmt, P) => { let s = ""; for (let i = 0; i <= 4; i++) { const v = lo + (hi - lo) * i / 4, y = Y(v); s += `<line x1="${L}" x2="${VW - R}" y1="${y}" y2="${y}" stroke="${GRID}"/><text x="${L - 6}" y="${y + 4}" font-size="11" fill="${INK2}" text-anchor="end">${fmt(v)}</text>`; } return s; };
  h += yt(0, latMax, Y1, v => v.toFixed(v < 10 ? 1 : 0)) + yt(0, errMax, Y2, v => (v * 100).toFixed(v < 0.1 ? 1 : 0) + "%");
  h += `<text x="14" y="${(P1.y0 + P1.y1) / 2}" font-size="12" fill="${INK}" transform="rotate(-90 14 ${(P1.y0 + P1.y1) / 2})" text-anchor="middle">p95 latency (s)</text>`;
  h += `<text x="14" y="${(P2.y0 + P2.y1) / 2}" font-size="12" fill="${INK}" transform="rotate(-90 14 ${(P2.y0 + P2.y1) / 2})" text-anchor="middle">relative error</text>`;
  // thresholds
  h += `<line x1="${L}" x2="${VW - R}" y1="${Y1(r.cfg.sla_s)}" y2="${Y1(r.cfg.sla_s)}" stroke="${INK}" stroke-dasharray="6 4"/><text x="${VW - R - 4}" y="${Y1(r.cfg.sla_s) - 5}" font-size="11" fill="${INK}" text-anchor="end">SLA ${r.cfg.sla_s} s</text>`;
  h += `<line x1="${L}" x2="${VW - R}" y1="${Y2(r.cfg.tau)}" y2="${Y2(r.cfg.tau)}" stroke="${INK}" stroke-dasharray="6 4"/><text x="${VW - R - 4}" y="${Y2(r.cfg.tau) - 5}" font-size="11" fill="${INK}" text-anchor="end">tau ${Math.round(r.cfg.tau * 100)}%</text>`;
  // curves
  ovr.forEach((o, i) => {
    const pts = []; for (let j = 0; j < o.err.length; j++) { const s = o.err_t[j] - o.burst_end; if (inView(s)) pts.push([s, o.err[j]]); }
    h += `<path d="${stepPath(pts, Y2)}" fill="none" stroke="${OVERLAY_COL[i % 3]}" stroke-width="2" stroke-dasharray="5 3"/>`;
  });
  h += `<path d="${stepPath(lat, Y1)}" fill="none" stroke="${BLUE}" stroke-width="2.2"/>`;
  h += `<path d="${stepPath(err, Y2)}" fill="none" stroke="${BLUE}" stroke-width="2.4"/>`;
  if (measured) h += `<path d="${stepPath(measured.filter(d => inView(d[0])), Y2)}" fill="none" stroke="${ORANGE}" stroke-width="2.4"/>`;
  // crossing markers
  if (r.T_perf !== null) {
    const i = Math.min(r.p95.length - 1, Math.round(b1 + r.T_perf));
    h += `<circle cx="${X(r.T_perf)}" cy="${Y1(r.p95[i])}" r="6" fill="#fff" stroke="${BLUE}" stroke-width="3"/>`;
    const right = X(r.T_perf) < VW - 330;
    h += `<text x="${X(r.T_perf) + (right ? 10 : -10)}" y="${Y1(r.p95[i]) - 12}" font-size="12" font-weight="650" fill="${BLUE}" text-anchor="${right ? "start" : "end"}">latency back under SLA: ${fmtDur(r.T_perf)}</text>`;
  }
  if (r.T_acc !== null) {
    const j = r.err_t.findIndex(t => t - b1 >= r.T_acc);
    h += `<circle cx="${X(r.T_acc)}" cy="${Y2(r.err[j])}" r="6" fill="#fff" stroke="${BLUE}" stroke-width="3"/>`;
  }
  // accuracy-debt label: the loudest thing on the page
  const mid = (X(dStart) + X(dEnd)) / 2;
  if (debt !== null && debt > 0) {
    const label = `ACCURACY DEBT  ${fmtDur(debt)}`, wpx = Math.max(150, label.length * 9.6);
    const narrow = X(dEnd) - X(dStart) < wpx + 24, cx = narrow ? X(dEnd) + wpx / 2 + 16 : mid;
    const by = Math.min(P2.y1 - 70, Math.max(P2.y0 + 8, (Y2(r.cfg.tau) + Y2(r.peak_err)) / 2 - 15));
    h += `<rect x="${cx - wpx / 2}" y="${by}" width="${wpx}" height="30" rx="6" fill="${DEBT}"/><text x="${cx}" y="${by + 20}" font-size="15" font-weight="800" fill="#fff" text-anchor="middle">${label}</text>`;
    h += `<text x="${narrow ? X(dEnd) + 12 : mid}" y="${P1.y0 + 20}" font-size="12" fill="${DEBT}" text-anchor="${narrow ? "start" : "middle"}" font-weight="650">latency is fine, results still wrong</text>`;
    h += `<line x1="${X(dStart)}" x2="${X(dEnd)}" y1="${by + 38}" y2="${by + 38}" stroke="${DEBT}" stroke-width="2.4" marker-start="url(#ar)" marker-end="url(#ar)"/>`;
  } else if (r.T_acc === null) {
    h += `<text x="${(X(0) + VW - R) / 2}" y="${P2.y0 + 24}" font-size="15" font-weight="800" fill="${DEBT}" text-anchor="middle">ACCURACY NEVER RECOVERS in this run</text>`;
  } else if (r.T_perf === null) {
    h += `<text x="${(X(0) + VW - R) / 2}" y="${P1.y0 + 20}" font-size="13" font-weight="700" fill="${DEBT}" text-anchor="middle">latency never recovers (backlog grows)</text>`;
  }
  h = `<defs><marker id="ar" viewBox="0 0 6 6" refX="3" refY="3" markerWidth="6" markerHeight="6"><circle cx="3" cy="3" r="2.5" fill="${DEBT}"/></marker></defs>` + h;
  h += `<line id="xh" x1="0" x2="0" y1="${P1.y0}" y2="${P2.y1}" stroke="${INK}" stroke-width="1" opacity="0"/>`;
  svg.innerHTML = h;
  svg._geom = { L, R, VW, xmin, xmax, b1, X };
}

function readouts(r, ovr) {
  const ratio = r.ratio === null ? "n/a" : r.ratio.toFixed(1) + "x";
  const cards = [
    ["T_perf", r.T_perf === null ? "never" : Math.round(r.T_perf), r.T_perf === null ? "" : "s after burst end"],
    ["T_acc", r.T_acc === null ? "never" : Math.round(r.T_acc), r.T_acc === null ? "" : "s after burst end"],
    ["ratio T_acc / T_perf", ratio, r.T_perf === 0 ? "T_perf 0: latency already under SLA" : "simulated: upper bound"],
    ["peak error", (r.peak_err * 100).toFixed(1) + "%", "worst window"],
    ["events dropped", r.dropped.toLocaleString(), `of ${r.n.toLocaleString()} (${(100 * r.dropped / r.n).toFixed(1)}%)`],
    ["repair cost", r.replayed ? r.worker_s.toFixed(1) : "0", r.cfg.recovery === "repair" ? "worker-s (replay dropped)" : r.cfg.recovery === "rebuild" ? "worker-s (replay window)" : "worker-s (no replay)"],
  ];
  $("readouts").innerHTML = cards.map(([k, v, u], i) => `<div class="card ${i === 1 ? "debt" : ""}"><div class="k">${k}</div><div class="v">${v}</div><div class="u">${u}</div></div>`).join("");
  let b;
  if (r.T_acc === null) b = `Accuracy <b>never</b> comes back within the run.`;
  else if (r.T_perf === null) b = `Latency <b>never</b> recovers under the SLA; accuracy recovers after ${fmtDur(r.T_acc)}.`;
  else if (r.T_acc - r.T_perf < 5) b = `Latency recovers in ${fmtDur(r.T_perf)} and accuracy in ${fmtDur(r.T_acc)}: <b>no accuracy debt</b> in this setting.`;
  else b = `Latency recovers in <b>${fmtDur(r.T_perf)}</b>. Accuracy stays wrong for <b>${fmtDur(r.T_acc)}</b>${r.ratio ? ` (${r.ratio.toFixed(1)}x longer)` : ""}.`;
  $("banner").innerHTML = b;
}

function overlayNote(ovr) {
  if (!ovr.length) return "";
  return " " + ovr.map((o, i) => `<span style="color:${OVERLAY_COL[i % 3]};font-weight:650">- - ${o.label}: T_acc ${fmtS(o.T_acc)}${o.worker_s ? ", " + o.worker_s.toFixed(1) + " worker-s" : ""}</span>`).join("; ");
}

let lastResult = null, measuredSeries = null;
function refresh() {
  syncControls();
  const r = simulate(toCfg(state), DATA);
  const ovr = overlays.map(o => { const rr = simulate(toCfg({ ...state, ...o.set }), DATA); rr.label = o.label; return rr; });
  measuredSeries = showMeasured ? MEASURED.map(([t, e]) => [t - r.burst_end, e]) : null;
  readouts(r, ovr);
  draw(r, ovr, measuredSeries);
  let n = note + overlayNote(ovr);
  if (showMeasured) {
    const mt = tAccSeries(MEASURED.map(d => d[0]), MEASURED.map(d => d[1]), r.burst_end, r.cfg.tau);
    n += ` <span style="color:${ORANGE};font-weight:650">Orange: measured Kafka + Flink run (random, 5x step 2 min, window 10 min, one run): T_acc ${fmtS(mt)}. Measured plateau is lower because the operator dropped 159 events against the simulator's 194 (estimator lag).</span>`;
    if (JSON.stringify(toCfg(state)) !== JSON.stringify(toCfg(DEFAULTS))) n += " <b>Controls differ from the measured run's configuration, so the comparison is not like for like.</b>";
  }
  $("note").innerHTML = n;
  lastResult = r;
  const leg = [[BLUE, "simulated"], ...(showMeasured ? [[ORANGE, "measured (Flink)"]] : []), [DEBT, "accuracy debt = T_acc - T_perf"], ["#f47230", "burst (shaded)"]];
  $("legend").innerHTML = leg.map(([c, t]) => `<span><i style="background:${c}"></i>${t}</span>`).join("") + ovr.map((o, i) => `<span><i style="background:${OVERLAY_COL[i % 3]}"></i>${o.label}</span>`).join("");
  document.querySelectorAll("#presets button").forEach(b => b.classList.toggle("on", b.dataset.p === activePreset));
  const mb = $("btn_measured"); if (mb) mb.classList.toggle("on", showMeasured);
}

const PRESETS = {
  spike: { label: "The spike blind spot", set: { burst_shape: "spike", burst_mult: 4, burst_len_s: 120, shedding: "random", recovery: "resume" },
    note: "A 4x spike: p95 latency crosses the SLA during the burst but is back under it by burst end (T_perf 0), so a latency monitor never alerts afterwards. The full window of accuracy debt is still there." },
  repair: { label: "Repair vs rebuild", set: { shedding: "random", recovery: "repair" }, overlays: [{ label: "rebuild", set: { recovery: "rebuild" } }, { label: "resume (no recovery)", set: { recovery: "resume" } }],
    note: "Replaying only the dropped events (repair) restores accuracy in about a minute; recomputing the whole window (rebuild) takes about five and costs roughly ten times more worker-seconds per second saved." },
  window: { label: "Window length law", set: { window_min: 10, shedding: "random", recovery: "resume" }, overlays: [{ label: "5 min window", set: { window_min: 5 } }, { label: "30 min window", set: { window_min: 30 } }],
    note: "T_acc tracks the window length: the shed events stay inside every window that covers them until they scroll out. (Seed 42 gives exactly 300 / 600 / 1800 s; the five-seed mean at 30 min is 1752 s, because the error can dip under tau up to one slide before the hole has fully scrolled out.)" },
};
function buildPresets() {
  const box = $("presets"); box.innerHTML = "";
  for (const [k, p] of Object.entries(PRESETS)) {
    const b = document.createElement("button"); b.textContent = p.label; b.dataset.p = k;
    b.onclick = () => { state = { ...DEFAULTS, ...p.set }; overlays = p.overlays || []; note = p.note; showMeasured = false; activePreset = k; refresh(); };
    box.append(b);
  }
  const m = document.createElement("button"); m.id = "btn_measured"; m.className = "measured"; m.textContent = "Replay our measured run";
  m.onclick = () => { if (showMeasured) { showMeasured = false; } else { state = { ...DEFAULTS }; overlays = []; note = ""; activePreset = null; showMeasured = true; } refresh(); };
  box.append(m);
  const r = document.createElement("button"); r.textContent = "Reset"; r.onclick = () => { state = { ...DEFAULTS }; overlays = []; note = ""; showMeasured = false; activePreset = null; refresh(); };
  box.append(r);
}

function wireTooltip() {
  const svg = $("chart"), tip = $("tip");
  svg.addEventListener("mousemove", (ev) => {
    const g = svg._geom, r = lastResult; if (!g || !r) return;
    const rect = svg.getBoundingClientRect(), px = (ev.clientX - rect.left) / rect.width * g.VW;
    if (px < g.L || px > g.VW - g.R) { tip.style.display = "none"; return; }
    const s = g.xmin + (px - g.L) / (g.VW - g.L - g.R) * (g.xmax - g.xmin), i = Math.max(0, Math.min(r.p95.length - 1, Math.round(g.b1 + s)));
    let j = -1; for (let k = 0; k < r.err_t.length; k++) { if (r.err_t[k] - g.b1 <= s) j = k; else break; }
    const xh = svg.querySelector("#xh"); xh.setAttribute("x1", px); xh.setAttribute("x2", px); xh.setAttribute("opacity", ".5");
    tip.innerHTML = `<b>${(s / 60).toFixed(1)} min after burst end</b><br>p95 latency: ${r.p95[i].toFixed(2)} s (SLA ${r.cfg.sla_s} s)<br>error: ${j >= 0 ? (r.err[j] * 100).toFixed(1) + "%" : "n/a"} (tau ${Math.round(r.cfg.tau * 100)}%)`;
    tip.style.display = "block"; tip.style.left = Math.min(ev.clientX - rect.left + 14, rect.width - 200) + "px"; tip.style.top = (ev.clientY - rect.top + 10) + "px";
  });
  svg.addEventListener("mouseleave", () => { tip.style.display = "none"; const xh = svg.querySelector("#xh"); if (xh) xh.setAttribute("opacity", "0"); });
}
let pending = false;
const _refresh = refresh; refresh = function () { if (pending) return; pending = true; requestAnimationFrame(() => { pending = false; _refresh(); }); };
buildControls(); buildPresets(); wireTooltip();
// deep links for live reviews: #preset=spike | #preset=repair | #preset=window | #measured
(function () {
  const h = location.hash.replace(/^#/, "");
  if (h === "measured") { document.getElementById("btn_measured").click(); return; }
  const m = /^preset=(\w+)$/.exec(h);
  if (m && PRESETS[m[1]]) document.querySelector(`#presets button[data-p="${m[1]}"]`).click();
  else _refresh();
})();
