// ---- Port of src/analysis/simulate.py + metrics.py (same parameter names) ----
// Times are seconds after the slice start t0 (2024-01-15 10:00). DATA = {t:[], key:[], pri:[], nkeys}.
const DEFAULT_CFG = {
  hours: 2, window_min: 10, slide_min: 1, top_k: 20,
  burst_at_min: 30, burst_len_min: 2, burst_mult: 5.0, burst_shape: "step",
  capacity_mult: 3.0, bucket_s: 5, shedding: "random", recovery: "resume",
  hold_s: 120, hold_keep: 0.8, repair_s: 60, rebuild_s: 300,
  tau: 0.05, sla_s: 2.0, seed: 42,
};

function burstProfile(shape, mult, nBins = 200) {
  const f = new Float64Array(nBins);
  for (let i = 0; i < nBins; i++) {
    const u = (i + 0.5) / nBins;
    if (shape === "step") f[i] = mult;
    else if (shape === "ramp") f[i] = 1 + (mult - 1) * u;
    else if (shape === "spike") f[i] = 1 + (mult - 1) * (1 - Math.abs(2 * u - 1));
    else if (shape === "sawtooth") f[i] = 1 + (mult - 1) * ((u * 3) % 1.0);
    else throw new Error("shape " + shape);
  }
  return f;
}
function roundHalfEven(x) {
  const r = Math.round(x), d = x - Math.floor(x);
  return (d === 0.5 && r % 2 !== 0) ? r - 1 : r;
}

// inject_burst: same RNG call order as Python (choice -> random(n) -> integers(1e9) -> sample)
function injectBurst(ev, b0, b1, mult, rng, shape) {
  const n0 = ev.t.length;
  const out = { t: Array.from(ev.t), key: Array.from(ev.key), pri: Array.from(ev.pri), syn: new Array(n0).fill(false) };
  const baseIdx = [];
  for (let i = 0; i < n0; i++) if (ev.t[i] >= b0 && ev.t[i] < b1) baseIdx.push(i);
  if (mult <= 1 || baseIdx.length === 0) return out;
  const f = burstProfile(shape, mult), nb = f.length;
  const ex = new Float64Array(nb); let sum = 0;
  for (let i = 0; i < nb; i++) { ex[i] = Math.max(f[i] - 1.0, 0); sum += ex[i]; }
  const mean0 = sum / nb;
  for (let i = 0; i < nb; i++) ex[i] = ex[i] * (mult - 1) / mean0;     // every shape delivers the same extra load
  sum = 0; for (let i = 0; i < nb; i++) sum += ex[i];
  const n = roundHalfEven(baseIdx.length * (sum / nb));
  if (n <= 0) return out;
  const p = Float64Array.from(ex, v => v / sum);
  const bins = rng.choiceP(n, p);
  const span = b1 - b0, offs = new Float64Array(n);
  for (let i = 0; i < n; i++) offs[i] = (bins[i] + rng.random()) / nb * span;
  const mt = new MT19937(rng.integers(1e9));
  const pick = mt.randint(baseIdx.length, n);
  for (let i = 0; i < n; i++) {
    const src = baseIdx[pick[i]];
    out.t.push(b0 + offs[i]); out.key.push(ev.key[src]); out.pri.push(ev.pri[src]); out.syn.push(true);
  }
  // sort_values("event_time"): numpy's unstable introsort, ported so tied timestamps order identically
  const ord = Array.from(numpyArgsort(Float64Array.from(out.t)));
  return { t: ord.map(i => out.t[i]), key: ord.map(i => out.key[i]), pri: ord.map(i => out.pri[i]), syn: ord.map(i => out.syn[i]) };
}

function tokenBucket(nPerSec, capS, depthS, hold, holdKeep) {
  const depth = capS * depthS; let bucket = depth;
  const out = new Float64Array(nPerSec.length);
  for (let i = 0; i < nPerSec.length; i++) {
    const n = nPerSec[i];
    bucket = Math.min(depth, bucket + capS);
    let a = Math.min(n, Math.floor(bucket));
    if (hold && hold[i]) a = Math.min(a, n * holdKeep);
    out[i] = a; bucket -= a;
  }
  return out;
}

function simulate(cfgIn, DATA) {
  const cfg = Object.assign({}, DEFAULT_CFG, cfgIn);
  const rng = new PCG64(cfg.seed);
  const T1 = cfg.hours * 3600, W = cfg.window_min * 60, S = cfg.slide_min * 60;
  const b0 = cfg.burst_at_min * 60, b1 = b0 + cfg.burst_len_min * 60;
  let nBefore = 0; for (let i = 0; i < DATA.t.length; i++) if (DATA.t[i] < b0) nBefore++;
  const capS = (nBefore / b0) * cfg.capacity_mult;
  const nSec = T1 + 1;                                  // idx_s: floor(t0) .. ceil(t1) inclusive

  const ev = injectBurst(DATA, b0, b1, cfg.burst_mult, rng, cfg.burst_shape);
  const N = ev.t.length;
  const sec = new Int32Array(N), nS = new Float64Array(nSec);
  for (let i = 0; i < N; i++) { sec[i] = Math.floor(ev.t[i]); nS[sec[i]]++; }

  // top-K keys by count (post-injection), exactly as pandas value_counts().head(top_k): keys in order of first
  // appearance, then Series.sort_values(ascending=False) = nargsort on the reversed array with numpy's unstable argsort
  const cnt = new Float64Array(DATA.nkeys), first = [];
  for (let i = 0; i < N; i++) { if (cnt[ev.key[i]] === 0) first.push(ev.key[i]); cnt[ev.key[i]]++; }
  const rev = Float64Array.from(first.map(k => cnt[k]).reverse());
  const ix = numpyArgsort(rev), nf = first.length;
  const order = Array.from(ix, q => first[nf - 1 - q]).reverse().slice(0, cfg.top_k);
  const slot = new Int32Array(DATA.nkeys).fill(-1); order.forEach((k, s) => { slot[k] = s; });

  // admit
  let hold = null;
  if (cfg.recovery === "hold" && cfg.shedding !== "backpressure") {
    hold = new Array(nSec); for (let i = 0; i < nSec; i++) hold[i] = i >= b1 && i < b1 + cfg.hold_s;
  }
  const adm = tokenBucket(nS, capS, cfg.bucket_s, hold, cfg.hold_keep);
  const keepRate = new Float64Array(nSec);
  for (let i = 0; i < nSec; i++) keepRate[i] = nS[i] > 0 ? Math.min(adm[i] / nS[i], 1.0) : 1.0;
  const kept = new Uint8Array(N), weight = new Float64Array(N);
  const sh = cfg.shedding;
  if (sh === "backpressure") { kept.fill(1); weight.fill(1); }
  else if (sh === "random" || sh === "reweight") {
    for (let i = 0; i < N; i++) {
      const u = rng.random(), kr = keepRate[sec[i]];
      kept[i] = u < kr ? 1 : 0; weight[i] = sh === "reweight" ? 1.0 / kr : 1.0;
    }
  } else if (sh === "ratelimit") {
    const seen = new Float64Array(nSec);
    for (let i = 0; i < N; i++) { kept[i] = seen[sec[i]] < adm[sec[i]] ? 1 : 0; seen[sec[i]]++; weight[i] = 1.0; }
  } else if (sh === "value") {
    const bySec = new Map();
    for (let i = 0; i < N; i++) { if (!bySec.has(sec[i])) bySec.set(sec[i], []); bySec.get(sec[i]).push(i); }
    for (const [s, idxs] of bySec) {
      const ord = idxs.slice().sort((a, b) => ev.pri[b] - ev.pri[a] || a - b);   // priority desc, stable
      ord.forEach((i, rank) => { kept[i] = rank < adm[s] ? 1 : 0; weight[i] = 1.0; });
    }
  } else throw new Error("shedding " + sh);
  let dropped = 0;
  for (let i = 0; i < N; i++) { if (!kept[i]) { weight[i] = 0; dropped++; } }
  if (cfg.recovery === "repair" || cfg.recovery === "rebuild") weight.fill(1.0);   // replay supersedes reweighting

  // backlog latency model: delay = backlog / capacity
  const aKept = new Float64Array(nSec);
  for (let i = 0; i < N; i++) if (kept[i]) aKept[sec[i]]++;
  const delay = new Float64Array(nSec); let backlog = 0;
  for (let i = 0; i < nSec; i++) { backlog = Math.max(0, backlog + aKept[i] - capS); delay[i] = backlog / capS; }

  // processing times: NaN = never counted
  const proc = new Float64Array(N);
  const lag = cfg.recovery === "repair" ? cfg.repair_s : cfg.recovery === "rebuild" ? cfg.rebuild_s : null;
  for (let i = 0; i < N; i++) {
    if (kept[i]) proc[i] = ev.t[i] + Math.round(delay[sec[i]] * 1e9) / 1e9;   // pandas rounds to ns
    else proc[i] = lag !== null ? b1 + lag : NaN;
  }
  const w0 = b1 - W; let windowEvents = 0;
  for (let i = 0; i < N; i++) if (ev.t[i] > w0 && ev.t[i] <= b1) windowEvents++;

  // sliding windows (end t in (t0+W .. t1] every S): event counted in window t iff max(et, p) <= t < et + W
  const nWin = Math.floor((T1 - W) / S + 1e-9) + 1;
  const K = order.length, dT = new Float64Array(K * (nWin + 1)), dW = new Float64Array(K * (nWin + 1));
  const jhi = (et) => Math.min(nWin - 1, Math.ceil(et / S) - 1);
  const jlo = (x) => Math.max(0, Math.ceil((x - W) / S));
  for (let i = 0; i < N; i++) {
    const s = slot[ev.key[i]]; if (s < 0) continue;
    const hi = jhi(ev.t[i]);
    let lo = jlo(ev.t[i]);
    if (lo <= hi) { dT[s * (nWin + 1) + lo] += 1; dT[s * (nWin + 1) + hi + 1] -= 1; }
    if (!Number.isNaN(proc[i])) {
      lo = Math.max(jlo(ev.t[i]), jlo(proc[i]));          // p can precede et (replay time < event time): need both
      if (lo <= hi) { dW[s * (nWin + 1) + lo] += weight[i]; dW[s * (nWin + 1) + hi + 1] -= weight[i]; }
    }
  }
  const errT = new Float64Array(nWin), err = new Float64Array(nWin);
  const cT = new Float64Array(K), cW = new Float64Array(K);
  for (let j = 0; j < nWin; j++) {
    let num = 0, den = 0;
    for (let s = 0; s < K; s++) {
      cT[s] += dT[s * (nWin + 1) + j]; cW[s] += dW[s * (nWin + 1) + j];
      num += Math.abs(cW[s] - cT[s]); den += Math.max(cT[s], 1.0);
    }
    errT[j] = W + j * S; err[j] = num / den;
  }

  // metrics.py
  const tAcc = (m = 3) => {
    const idx = []; for (let j = 0; j < nWin; j++) if (errT[j] >= b1) idx.push(j);
    for (let q = m - 1; q < idx.length; q++) {
      let ok = true; for (let r = q - m + 1; r <= q; r++) if (!(err[idx[r]] <= cfg.tau)) { ok = false; break; }
      if (ok) return errT[idx[q - m + 1]] - b1;
    }
    return null;
  };
  const p95 = new Float64Array(nSec);
  for (let i = 0; i < nSec; i++) {
    const win = Array.from(delay.subarray(Math.max(0, i - 29), i + 1)).sort((a, b) => a - b);
    const pos = 0.95 * (win.length - 1), lo = Math.floor(pos), fr = pos - lo;
    p95[i] = lo + 1 < win.length ? win[lo] + (win[lo + 1] - win[lo]) * fr : win[lo];
  }
  const tPerf = (hold_s = 30) => {
    let first = 0; while (first < nSec && first < b1) first++;
    for (let i = first; i < nSec; i++) {
      if (i + hold_s > nSec - 1) break;
      let ok = true; for (let r = i; r < i + hold_s; r++) if (!(p95[r] <= cfg.sla_s)) { ok = false; break; }
      if (ok) return i - b1;
    }
    return null;
  };
  const ta = tAcc(), tp = tPerf();
  let peak = 0; for (let j = 0; j < nWin; j++) peak = Math.max(peak, err[j]);
  const replayed = cfg.recovery === "repair" ? dropped : cfg.recovery === "rebuild" ? windowEvents : 0;
  return {
    cfg, burst_start: b0, burst_end: b1, T_acc: ta, T_perf: tp,
    ratio: (ta !== null && tp !== null && tp > 0) ? ta / tp : null,
    peak_err: peak, dropped, window_events: windowEvents, n: N, cap_s: capS,
    replayed, worker_s: replayed / capS, err_t: errT, err, p95_t: null, p95,
    arrivals: nS, admitted: aKept
  };
}
// metrics.t_acc on an arbitrary (time, error) series, used for the measured Flink curve
function tAccSeries(times, errs, burstEnd, tau, m = 3) {
  const idx = []; for (let j = 0; j < times.length; j++) if (times[j] >= burstEnd) idx.push(j);
  for (let q = m - 1; q < idx.length; q++) {
    let ok = true; for (let r = q - m + 1; r <= q; r++) if (!(errs[idx[r]] <= tau)) { ok = false; break; }
    if (ok) return times[idx[q - m + 1]] - burstEnd;
  }
  return null;
}
if (typeof module !== "undefined") module.exports = { tAccSeries, simulate, DEFAULT_CFG, burstProfile };
