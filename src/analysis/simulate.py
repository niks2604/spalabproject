import numpy as np, pandas as pd, matplotlib.pyplot as plt, os
from metrics import window_error, t_acc, t_perf, error_area

CFG = dict(
    dataset="data/processed/nyc_events.parquet", start="2024-01-15 10:00",
    hours=2, window_min=10, slide_min=1, top_k=20,
    burst_at_min=30, burst_len_min=2, burst_mult=5.0, burst_shape="step",
    capacity_mult=3.0, bucket_s=5,      # 3x headroom, 5 s of buffer
    shedding="random", recovery="resume",
    hold_s=120, hold_keep=0.8,
    repair_s=60, rebuild_s=300,
    tau=0.05, sla_s=2.0, seed=42,
)


def load_slice(path, hours, start=None):
    ev = pd.read_parquet(path)
    t0 = ev.event_time.iloc[0] if start is None else pd.Timestamp(start)
    t1 = t0 + pd.Timedelta(hours=hours)
    ev = ev[(ev.event_time >= t0) & (ev.event_time < t1)].copy()
    return ev.reset_index(drop=True), t0, t1


def burst_profile(shape, mult, n_bins=200):
    """Arrival-rate multiplier across the burst, as a fraction of its duration."""
    u = (np.arange(n_bins) + 0.5) / n_bins
    if shape == "step":
        f = np.full(n_bins, float(mult))
    elif shape == "ramp":
        f = 1 + (mult - 1) * u                              # linear climb
    elif shape == "spike":
        f = 1 + (mult - 1) * (1 - np.abs(2 * u - 1))        # triangle, peak at centre
    elif shape == "sawtooth":
        f = 1 + (mult - 1) * ((u * 3) % 1.0)                # three teeth
    else:
        raise ValueError(shape)
    return f


def inject_burst(ev, b0, b1, mult, rng, shape="step"):
    ev = ev.copy()
    ev["synthetic"] = False
    base = ev[(ev.event_time >= b0) & (ev.event_time < b1)]
    if mult <= 1 or len(base) == 0:
        return ev
    excess = np.clip(burst_profile(shape, mult) - 1.0, 0, None)
    excess = excess * (mult - 1) / excess.mean()   # every shape delivers the same extra load
    n = int(round(len(base) * excess.mean()))
    if n <= 0:
        return ev
    bins = rng.choice(len(excess), size=n, p=excess / excess.sum())
    span = (b1 - b0).total_seconds()
    offs = (bins + rng.random(n)) / len(excess) * span
    extra = base.sample(n, replace=True, random_state=int(rng.integers(1e9))).copy()
    extra["event_time"] = b0 + pd.to_timedelta(offs, unit="s")
    extra["synthetic"] = True
    out = pd.concat([ev, extra], ignore_index=True).sort_values("event_time")
    return out.reset_index(drop=True)


def token_bucket(n_per_sec, cap_s, depth_s, hold=None, hold_keep=1.0):
    """How many events each second the system can take. A full bucket absorbs
    ordinary variation, so shedding only starts under sustained overload."""
    depth = cap_s * depth_s
    bucket = depth
    out = np.empty(len(n_per_sec))
    for i, n in enumerate(n_per_sec):
        bucket = min(depth, bucket + cap_s)
        a = min(n, float(np.floor(bucket)))
        if hold is not None and hold[i]:
            a = min(a, n * hold_keep)
        out[i] = a
        bucket -= a
    return out


def admit(ev, cfg, cap_s, rng, burst_end, idx_s):
    """Decide which events the system counts. Returns ev with 'kept' and 'weight'."""
    ev = ev.copy()
    sec = ev.event_time.dt.floor("s")
    n_s = sec.value_counts().reindex(idx_s, fill_value=0).sort_index()

    hold = None
    if cfg["recovery"] == "hold" and cfg["shedding"] != "backpressure":
        hold = ((idx_s >= burst_end) &
                (idx_s < burst_end + pd.Timedelta(seconds=cfg["hold_s"])))

    adm_s = pd.Series(token_bucket(n_s.to_numpy(float), cap_s, cfg["bucket_s"],
                                   hold, cfg["hold_keep"]), index=idx_s)
    keep_rate_s = (adm_s / n_s.replace(0, np.nan)).fillna(1.0).clip(upper=1.0)

    adm = sec.map(adm_s).to_numpy()
    keep_rate = sec.map(keep_rate_s).to_numpy()
    s = cfg["shedding"]

    if s == "backpressure":
        ev["kept"], ev["weight"] = True, 1.0
    elif s in ("random", "reweight"):
        ev["kept"] = rng.random(len(ev)) < keep_rate
        ev["weight"] = (1.0 / keep_rate) if s == "reweight" else 1.0
    elif s == "ratelimit":
        ev["kept"] = ev.groupby(sec).cumcount().to_numpy() < adm
        ev["weight"] = 1.0
    elif s == "value":
        tmp = ev.assign(_s=sec)
        rank = (tmp.sort_values(["_s", "priority"], ascending=[True, False], kind="stable")
                   .groupby("_s").cumcount().reindex(ev.index).to_numpy())
        ev["kept"] = rank < adm                       # priority events survive first
        ev["weight"] = 1.0
    else:
        raise ValueError(s)

    ev.loc[~ev.kept, "weight"] = 0.0
    return ev


def queue_delay(ev, cap_s, idx_s):
    """Backlog model: delay = backlog / capacity."""
    sec = ev.loc[ev.kept, "event_time"].dt.floor("s")
    a = sec.value_counts().reindex(idx_s, fill_value=0).sort_index().to_numpy(float)
    backlog, b = np.empty(len(a)), 0.0
    for i, x in enumerate(a):
        b = max(0.0, b + x - cap_s)
        backlog[i] = b
    return pd.Series(backlog / cap_s, index=idx_s)


def processing_times(ev, delay, cfg, burst_end):
    """When each event actually reaches the window. NaT = never counted."""
    d = ev.event_time.dt.floor("s").map(delay).to_numpy()
    proc = ev.event_time + pd.to_timedelta(d, unit="s")
    proc = proc.where(ev.kept, pd.NaT)
    if cfg["recovery"] in ("repair", "rebuild"):
        lag = cfg["repair_s"] if cfg["recovery"] == "repair" else cfg["rebuild_s"]
        proc = proc.where(ev.kept, burst_end + pd.Timedelta(seconds=lag))
    return proc


def windowed(ev, cfg, t0, t1, keys, weight_col, proc=None):
    """Sliding-window weighted counts per key, as seen at window-emission time."""
    W = pd.Timedelta(minutes=cfg["window_min"])
    S = pd.Timedelta(minutes=cfg["slide_min"])
    sub = ev[ev.key.isin(keys)]
    p = None if proc is None else proc[sub.index]
    rows = {}
    for t in pd.date_range(t0 + W, t1, freq=S):
        m = (sub.event_time > t - W) & (sub.event_time <= t)
        if p is not None:
            m &= p.notna() & (p <= t)
        rows[t] = sub.loc[m].groupby("key")[weight_col].sum()
    return pd.DataFrame(rows).T.reindex(columns=keys).fillna(0.0)


def run(cfg):
    rng = np.random.default_rng(cfg["seed"])
    ev, t0, t1 = load_slice(cfg["dataset"], cfg["hours"], cfg["start"])
    b0 = t0 + pd.Timedelta(minutes=cfg["burst_at_min"])
    b1 = b0 + pd.Timedelta(minutes=cfg["burst_len_min"])
    idx_s = pd.date_range(t0.floor("s"), t1.ceil("s"), freq="1s")

    normal_s = len(ev[ev.event_time < b0]) / (b0 - t0).total_seconds()
    cap_s = normal_s * cfg["capacity_mult"]

    ev = inject_burst(ev, b0, b1, cfg["burst_mult"], rng, cfg["burst_shape"])
    ev["ones"] = 1.0
    keys = ev.key.value_counts().head(cfg["top_k"]).index.tolist()

    ev = admit(ev, cfg, cap_s, rng, b1, idx_s)
    if cfg["recovery"] in ("repair", "rebuild"):
        ev["weight"] = 1.0          # replayed events count; replay supersedes reweighting
    delay = queue_delay(ev, cap_s, idx_s)
    proc = processing_times(ev, delay, cfg, b1)

    w0 = b1 - pd.Timedelta(minutes=cfg["window_min"])
    window_events = int(((ev.event_time > w0) & (ev.event_time <= b1)).sum())

    truth = windowed(ev, cfg, t0, t1, keys, "ones")
    test = windowed(ev, cfg, t0, t1, keys, "weight", proc=proc)

    err = window_error(truth, test)
    p95 = delay.rolling(30, min_periods=1).quantile(0.95)   # 30 s monitoring window
    ta, tp = t_acc(err, b1, cfg["tau"]), t_perf(p95, b1, cfg["sla_s"])

    return dict(cfg=cfg, err=err, p95=p95, burst_end=b1,
                base_err=round(float(err[err.index < b0].max()), 4),
                base_p95=round(float(p95[p95.index < b0].max()), 2),
                dropped=int((~ev.kept).sum()), window_events=window_events,
                n=len(ev), cap_s=round(cap_s, 2),
                T_acc=ta, T_perf=tp, ratio=(ta / tp if tp and tp > 0 else np.nan),
                peak_err=float(err.max()), area=error_area(err))


if __name__ == "__main__":
    pd.set_option("display.width", 200); pd.set_option("display.max_columns", 20)
    os.makedirs("figures", exist_ok=True)
    runs, rows = {}, []
    for s in ["backpressure", "random", "reweight", "ratelimit", "value"]:
        r = run({**CFG, "shedding": s})
        runs[s] = r
        rows.append({k: r[k] for k in
                     ["T_acc", "T_perf", "ratio", "peak_err", "area", "dropped",
                      "base_err", "base_p95"]} | {"shedding": s})

    g = runs["random"]
    print(f"start={CFG['start']}  events={g['n']}  capacity={g['cap_s']}/s  "
          f"bucket={CFG['bucket_s']}s  window={CFG['window_min']}min  "
          f"burst={CFG['burst_mult']}x {CFG['burst_shape']} for {CFG['burst_len_min']}min\n")
    print(pd.DataFrame(rows).set_index("shedding").round(3))
    print("\nbase_err: worst pre-burst error (want ~0).")
    print("base_p95: worst pre-burst latency. If close to sla_s "
          f"({CFG['sla_s']}s), the SLA is too tight and T_perf cannot settle.")

    plt.figure(figsize=(11, 4))
    for s, r in runs.items():
        x = (r["err"].index - r["burst_end"]).total_seconds() / 60
        plt.plot(x, r["err"] * 100, label=s, lw=1.4)
    plt.axvline(0, color="k", lw=0.8, ls="--")
    plt.axhline(CFG["tau"] * 100, color="r", lw=0.8, ls=":", label="tau = 5%")
    plt.xlabel("minutes after burst end"); plt.ylabel("relative error (%)")
    plt.title("Accuracy debt by shedding strategy (recovery = resume)")
    plt.legend(); plt.tight_layout()
    plt.savefig("figures/sim_shedding.png", dpi=150)
    print("Saved figures/sim_shedding.png")