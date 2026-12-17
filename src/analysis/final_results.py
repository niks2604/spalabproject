"""Every table and figure the report needs, from results/*.csv.

Run from the project root:  python src/analysis/final_results.py [T1 F3 F5 ...]
Sections that need files that do not exist (the Flink CSVs) are skipped with a note.
"""
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import os
import numpy as np, pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

# palette: reference categorical slots 1-2 (light surface); neutral inks for everything else
BLUE, ORANGE = "#257de0", "#f47230"
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
plt.rcParams.update({"font.size": 10, "axes.edgecolor": INK2, "axes.labelcolor": INK,
                     "xtick.color": INK2, "ytick.color": INK2, "text.color": INK,
                     "axes.spines.top": False, "axes.spines.right": False,
                     "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8,
                     "axes.axisbelow": True, "figure.dpi": 150, "savefig.dpi": 150})

RES, FIG = "results", "figures"
SHED = ["backpressure", "random", "reweight", "ratelimit", "value"]
REC = ["resume", "hold", "repair", "rebuild"]
os.makedirs(RES, exist_ok=True); os.makedirs(FIG, exist_ok=True)


def need(*paths):
    missing = [p for p in paths if not os.path.exists(p)]
    if missing:
        print(f"  skipped: missing {', '.join(missing)}")
    return not missing


def pm(x, nd=1):
    """mean +/- sample std over seeds."""
    x = pd.Series(x).dropna()
    return "n/a" if x.empty else f"{x.mean():.{nd}f} ± {x.std(ddof=1):.{nd}f}"


def t1():
    """T1: shedding x recovery, mean +/- std over the 5 seeds of sweep A."""
    print("T1  shedding x recovery (mean ± std over seeds; results/grid_A.csv)")
    if not need(f"{RES}/grid_A.csv"):
        return
    a = pd.read_csv(f"{RES}/grid_A.csv")
    rows = []
    for s in SHED:
        for r in REC:
            g = a[(a.shedding == s) & (a.recovery == r)]
            rows.append({"shedding": s, "recovery": r, "seeds": len(g),
                         "T_acc (s)": pm(g.T_acc, 0), "T_perf (s)": pm(g.T_perf, 1),
                         "ratio": pm(g.ratio, 2), "peak error": pm(g.peak_err, 3),
                         "area (err·s)": pm(g.area, 1)})
    t = pd.DataFrame(rows)
    t.to_csv(f"{RES}/T1_shedding_x_recovery.csv", index=False)
    with open(f"{RES}/T1_shedding_x_recovery.md", "w") as f:
        f.write(t.to_markdown(index=False))
    print(t.to_string(index=False))


def slice_capacity(cfg=None):
    """capacity_mult x pre-burst arrival rate for the default slice, as simulate.run() computes it."""
    from simulate import CFG, load_slice
    cfg = cfg or CFG
    ev, t0, _ = load_slice(cfg["dataset"], cfg["hours"], cfg["start"])
    b0 = t0 + pd.Timedelta(minutes=cfg["burst_at_min"])
    return cfg["capacity_mult"] * len(ev[ev.event_time < b0]) / (b0 - t0).total_seconds()


def t2():
    """T2: recovery cost. Worker-seconds = replayed events / capacity; repair replays the
    dropped events, rebuild replays the whole window. Cost per second saved = worker-s / T_acc saved."""
    print("T2  recovery cost (random shedding; results/grid_A.csv and results/old_config_repair_cost.csv)")
    if not need(f"{RES}/grid_A.csv", "data/processed/nyc_events.parquet"):
        return
    a = pd.read_csv(f"{RES}/grid_A.csv"); a = a[a.shedding == "random"]
    cap = slice_capacity()
    rows, per_seed = [], []
    for sd, g in a.groupby("seed"):
        g = g.set_index("recovery")
        base = g.loc["resume", "T_acc"]
        rec = {}
        for r in REC:
            replayed = {"repair": g.loc["repair", "dropped"], "rebuild": g.loc["rebuild", "window_events"]}.get(r, 0)
            saved = base - g.loc[r, "T_acc"]
            ws = replayed / cap
            rec[r] = dict(seed=sd, recovery=r, T_acc=g.loc[r, "T_acc"], saved=saved, replayed=replayed, worker_s=ws,
                          cost=(ws / saved if saved > 0 and ws > 0 else np.nan))
        per_seed += list(rec.values())
        per_seed.append(dict(seed=sd, recovery="rebuild/repair efficiency", cost=rec["rebuild"]["cost"] / rec["repair"]["cost"]))
    d = pd.DataFrame(per_seed)
    for r in REC + ["rebuild/repair efficiency"]:
        g = d[d.recovery == r]
        rows.append({"configuration": f"capacity {cap:.2f}/s, slice 2024-01-15 10:00 (5 seeds)", "recovery": r,
                     "T_acc (s)": pm(g.T_acc, 0) if r in REC else "", "T_acc saved (s)": pm(g.saved, 0) if r in REC else "",
                     "replayed events": pm(g.replayed, 0) if r in REC else "",
                     "worker-s": pm(g.worker_s, 1) if r in REC else "",
                     "cost per s saved": pm(g.cost, 2) if r in REC else pm(g.cost, 1) + "x"})
    if os.path.exists(f"{RES}/old_config_repair_cost.csv"):
        o = pd.read_csv(f"{RES}/old_config_repair_cost.csv").set_index("recovery")
        for r in REC:
            rows.append({"configuration": f"capacity {o.capacity_per_s.iloc[0]:.2f}/s, slice 2024-01-01 (seed 42)", "recovery": r,
                         "T_acc (s)": f"{o.loc[r, 'T_acc']:.0f}", "T_acc saved (s)": f"{o.loc[r, 'T_acc_saved_s']:.0f}",
                         "replayed events": f"{o.loc[r, 'replayed']:.0f}", "worker-s": f"{o.loc[r, 'extra_worker_s']:.1f}",
                         "cost per s saved": "" if np.isnan(o.loc[r, "cost_per_s_saved"]) else f"{o.loc[r, 'cost_per_s_saved']:.2f}"})
        rows.append({"configuration": f"capacity {o.capacity_per_s.iloc[0]:.2f}/s, slice 2024-01-01 (seed 42)",
                     "recovery": "rebuild/repair efficiency", "cost per s saved":
                     f"{o.loc['rebuild', 'cost_per_s_saved'] / o.loc['repair', 'cost_per_s_saved']:.1f}x"})
    t = pd.DataFrame(rows).fillna("")
    t.to_csv(f"{RES}/T2_recovery_cost.csv", index=False)
    with open(f"{RES}/T2_recovery_cost.md", "w") as f:
        f.write(t.to_markdown(index=False))
    print(t.to_string(index=False))


def t5():
    """T5: NYC against Bengaluru, same simulator, `resume` recovery, mean +/- std over the 5 seeds.
    NYC rows come from results/grid_A.csv; the Bengaluru rows are run here with run_blr.BLR
    (the grid scripts have no Bengaluru sweep) and saved to results/T5_blr_runs.csv."""
    print("T5  NYC vs Bengaluru (resume recovery)")
    if not need(f"{RES}/grid_A.csv", "data/processed/blr_events.parquet"):
        return
    from simulate import run
    from run_blr import BLR
    import grid
    path = f"{RES}/T5_blr_runs.csv"
    runs = []
    for sh in SHED:
        for sd in grid.SEEDS:
            r = run({**BLR, "shedding": sh, "recovery": "resume", "seed": sd})
            runs.append(dict(shedding=sh, seed=sd, T_acc=r["T_acc"], T_perf=r["T_perf"], ratio=r["ratio"],
                             peak_err=r["peak_err"], area=r["area"], dropped=r["dropped"], events=r["n"], cap_s=r["cap_s"]))
    b = pd.DataFrame(runs); b.to_csv(path, index=False)
    a = pd.read_csv(f"{RES}/grid_A.csv"); a = a[a.recovery == "resume"]
    rows = []
    for sh in SHED:
        for name, g in (("NYC", a[a.shedding == sh]), ("Bengaluru", b[b.shedding == sh])):
            rows.append({"shedding": sh, "dataset": name, "T_acc (s)": pm(g.T_acc, 0), "T_perf (s)": pm(g.T_perf, 1),
                         "ratio": pm(g.ratio, 2), "peak error": pm(g.peak_err, 3), "dropped": pm(g.dropped, 0)})
    t = pd.DataFrame(rows)
    t.to_csv(f"{RES}/T5_nyc_vs_blr.csv", index=False)
    with open(f"{RES}/T5_nyc_vs_blr.md", "w") as f:
        f.write(t.to_markdown(index=False))
    print(t.to_string(index=False))
    print(f"  Bengaluru: {int(b.events.iloc[0])} events, capacity {b.cap_s.iloc[0]:.2f}/s; "
          f"NYC: 8,690 events, capacity {slice_capacity():.2f}/s")


MEASURED = ["random", "reweight", "ratelimit", "value"]      # backpressure is the ground truth
ACCEL = 60.0                                                  # replay speed of the Flink runs


def _measured_inputs():
    """Top-20 keys (as in the simulator) and the trimmed window index of the Flink runs."""
    from simulate import CFG, load_slice, inject_burst
    ev, t0, _ = load_slice(CFG["dataset"], CFG["hours"], CFG["start"])
    b0 = t0 + pd.Timedelta(minutes=CFG["burst_at_min"]); b1 = b0 + pd.Timedelta(minutes=CFG["burst_len_min"])
    ev = inject_burst(ev, b0, b1, CFG["burst_mult"], np.random.default_rng(CFG["seed"]), CFG["burst_shape"])
    keys = [str(k) for k in ev.key.value_counts().head(CFG["top_k"]).index]
    return CFG, keys, t0, b0, b1


def measured_run(strategy, keys, t0, b1, tau, sla):
    """Measured T_acc / T_perf for one Flink run, with the metrics.py definitions.
    error: window_error(truth = flink_test_backpressure `count`, test = this run's `weighted`),
           top-20 keys, windows ending 10:10 to 12:00.
    latency (a), per window: emit - max(produce) over ALL the window's events, i.e. the minimum of
           the per-(window, key) latencies; one value per window, held between windows.
    latency (b), per event: rolling 30 s p95 of produce->processed latency, one value per second."""
    from metrics import window_error, t_acc, t_perf
    w0, w1 = t0 + pd.Timedelta(minutes=10), t0 + pd.Timedelta(hours=2)

    def piv(name, col):
        f = pd.read_csv(f"{RES}/{name}.csv", parse_dates=["window_end"]); f["key"] = f.key.astype(str)
        p = f.pivot(index="window_end", columns="key", values=col).reindex(columns=keys).fillna(0.0)
        return p[(p.index >= w0) & (p.index <= w1)]

    truth = piv("flink_test_backpressure", "count")
    err = window_error(truth, piv(f"flink_test_{strategy}", "weighted").reindex(truth.index).fillna(0.0))
    L = pd.read_csv(f"{RES}/flink_latency_{strategy}.csv", parse_dates=["window_end"])
    wl = L.groupby("window_end").latency_ms.min() / 1000            # wall seconds, one per window
    wl_s = wl.reindex(pd.date_range(wl.index.min(), wl.index.max(), freq="1s")).ffill()
    E = pd.read_csv(f"{RES}/flink_events_{strategy}.csv"); E = E[E.admitted == 1]
    E["t"] = pd.to_datetime(E.event_time_ms, unit="ms")
    ep = (E.set_index("t").lat_ms.sort_index() / 1000).rolling("30s").quantile(0.95)
    ep = ep.groupby(ep.index.floor("s")).last().reindex(pd.date_range(t0, w1, freq="1s")).ffill()
    b0 = b1 - pd.Timedelta(minutes=2)
    pre = wl[(wl.index >= w0) & (wl.index <= b0)]
    burst = wl[(wl.index >= b0) & (wl.index <= b1 + pd.Timedelta(minutes=6))]
    return dict(err=err, T_acc=t_acc(err, b1, tau), peak_err=float(err.max()),
                T_perf_window=t_perf(wl_s, b1, sla), T_perf_event=t_perf(ep, b1, sla),
                baseline_window_s=float(pre.median()), peak_window_s=float(burst.max()),
                peak_event_p95_s=float(ep[(ep.index >= b0) & (ep.index <= b1 + pd.Timedelta(minutes=5))].max()))


def t6():
    """T6: simulated against measured (Phase II). Simulator = results/grid_A.csv (resume, seed 42 on
    the same stream as the Flink run; 5-seed mean +/- std in brackets). Measured = the A3 Flink runs."""
    print("T6  simulated vs measured (A3 Flink runs, recovery = resume)")
    flink = [f"{RES}/flink_{k}_{s}.csv" for s in SHED for k in ("test", "events", "latency")]
    if not need(f"{RES}/grid_A.csv", "data/processed/nyc_events.parquet", *flink):
        return
    CFG, keys, t0, b0, b1 = _measured_inputs()
    a = pd.read_csv(f"{RES}/grid_A.csv"); a = a[a.recovery == "resume"]
    rows, wide, series = [], [], []
    for sh in MEASURED:
        m = measured_run(sh, keys, t0, b1, CFG["tau"], CFG["sla_s"])
        g = a[a.shedding == sh]; g42 = g[g.seed == 42].iloc[0]
        e = pd.read_csv(f"{RES}/flink_events_{sh}.csv"); drops = int((e.admitted == 0).sum())
        ratio_m = m["T_acc"] / m["T_perf_window"] if m["T_perf_window"] and m["T_perf_window"] > 0 else np.nan
        m["err"].rename("relative_error").rename_axis("window_end").reset_index().to_csv(f"{RES}/flink_error_{sh}.csv", index=False)
        fmt = lambda x, nd=0: "n/a" if pd.isna(x) else f"{x:.{nd}f}"
        rows.append({"strategy": sh,
                     "T_acc sim": f"{g42.T_acc:.0f} ({pm(g.T_acc, 0)})", "T_acc measured": fmt(m["T_acc"]),
                     "T_perf sim": f"{g42.T_perf:.0f} ({pm(g.T_perf, 1)})", "T_perf measured": fmt(m["T_perf_window"]),
                     "T_perf measured, per-event p95": fmt(m["T_perf_event"]),
                     "ratio sim": f"{g42.ratio:.1f} ({pm(g.ratio, 1)})", "ratio measured": fmt(ratio_m, 1),
                     "dropped sim": f"{int(g42.dropped)} ({pm(g.dropped, 0)})", "dropped measured": drops,
                     "peak error sim": f"{g42.peak_err:.3f} ({pm(g.peak_err, 3)})", "peak error measured": f"{m['peak_err']:.3f}"})
        wide.append({"strategy": sh, "baseline window latency (wall s)": round(m["baseline_window_s"], 2),
                     "peak window latency (wall s)": round(m["peak_window_s"], 2),
                     "peak window latency x60 (simulated-time s)": round(m["peak_window_s"] * ACCEL, 0),
                     "peak per-event p95 (wall s)": round(m["peak_event_p95_s"], 2)})
    t = pd.DataFrame(rows); t.to_csv(f"{RES}/T6_sim_vs_measured.csv", index=False)
    lat = pd.DataFrame(wide); lat.to_csv(f"{RES}/T6_measured_latency.csv", index=False)
    with open(f"{RES}/T6_sim_vs_measured.md", "w") as f:
        f.write(t.to_markdown(index=False) + "\n\n" + lat.to_markdown(index=False))
    print(t.to_string(index=False)); print(); print(lat.to_string(index=False))
    print("  simulator cells: seed 42 (5-seed mean ± std). Measured T_perf uses a 2 s SLA in WALL seconds;")
    print("  at 60x replay the simulator's 2 s corresponds to about 33 ms of wall time, below the pipeline's noise floor.")


def t6_short():
    """T6S: the 1x short-slice comparison (profile `short`: 20 event-min, window 5 min, slide 30 s,
    5x step burst at minute 8 for 2 min). Wall time = event time, so the 2 s SLA is the same unit on
    both sides. Truth for the error is the simulator's un-shed windowed count; the 2-hour run showed
    the Flink ground-truth job equals it exactly, and no backpressure run was made at 1x.
    T_perf (measured) = t_perf of the per-event rolling-30 s p95 of produce->processed latency."""
    print("T6S 1x short-slice: simulated vs measured")
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "flink"))
    from profiles import SHORT
    from simulate import CFG, run, load_slice, inject_burst, windowed
    from metrics import window_error, t_acc, t_perf
    strategies = [s for s in ("random", "ratelimit") if os.path.exists(f"{RES}/flink_events_{s}_short.csv")]
    if not need("data/processed/nyc_events.parquet") or not strategies:
        return
    rows = []
    for sh in strategies:
        cfg = {**CFG, **SHORT, "shedding": sh, "recovery": "resume"}
        r = run(cfg); b1 = r["burst_end"]
        ev, t0, t1 = load_slice(cfg["dataset"], cfg["hours"], cfg["start"])
        b0 = b1 - pd.Timedelta(minutes=cfg["burst_len_min"])
        ev = inject_burst(ev, b0, b1, cfg["burst_mult"], np.random.default_rng(cfg["seed"]), cfg["burst_shape"])
        ev["ones"] = 1.0
        keys = ev.key.value_counts().head(cfg["top_k"]).index.tolist()
        truth = windowed(ev, cfg, t0, t1, keys, "ones")
        f = pd.read_csv(f"{RES}/flink_test_{sh}_short.csv", parse_dates=["window_end"]); f["key"] = f.key.astype(str)
        test = (f.pivot(index="window_end", columns="key", values="weighted")
                  .reindex(index=truth.index, columns=[str(k) for k in keys]).fillna(0.0))
        test.columns = truth.columns
        err = window_error(truth, test)
        err.rename("relative_error").rename_axis("window_end").reset_index().to_csv(f"{RES}/flink_error_{sh}_short.csv", index=False)
        E = pd.read_csv(f"{RES}/flink_events_{sh}_short.csv")
        A = E[E.admitted == 1].copy(); A["t"] = pd.to_datetime(A.event_time_ms, unit="ms")
        ep = (A.set_index("t").lat_ms.sort_index() / 1000).rolling("30s").quantile(0.95)
        ep = ep.groupby(ep.index.floor("s")).last().reindex(pd.date_range(t0, t1, freq="1s")).ffill()
        ep.rename("p95_s").rename_axis("t").reset_index().to_csv(f"{RES}/flink_p95_{sh}_short.csv", index=False)
        ta, tp = t_acc(err, b1, cfg["tau"]), t_perf(ep, b1, cfg["sla_s"])
        pre = ep[ep.index < b0]
        rows.append({"strategy": sh,
                     "T_acc sim": r["T_acc"], "T_acc measured": ta,
                     "T_perf sim": r["T_perf"], "T_perf measured": tp,
                     "ratio sim": round(r["ratio"], 1), "ratio measured": round(ta / tp, 1) if tp and tp > 0 else np.nan,
                     "dropped sim": r["dropped"], "dropped measured": int((E.admitted == 0).sum()),
                     "peak error sim": round(r["peak_err"], 3), "peak error measured": round(float(err.max()), 3),
                     "peak p95 sim (s)": round(float(r["p95"].max()), 2), "peak p95 measured (s)": round(float(ep.max()), 2),
                     "pre-burst max p95 measured (s)": round(float(pre.max()), 2)})
    t = pd.DataFrame(rows); t.to_csv(f"{RES}/T6S_short_1x.csv", index=False)
    open(f"{RES}/T6S_short_1x.md", "w").write(t.to_markdown(index=False))
    print(t.T.to_string(header=False))


def f3():
    """F3: T_acc against window length, y = W reference line, error bars = std over seeds."""
    print("F3  T_acc vs window length (results/grid_C.csv)")
    if not need(f"{RES}/grid_C.csv"):
        return
    c = pd.read_csv(f"{RES}/grid_C.csv")
    g = (c.groupby(["recovery", "window_min"]).T_acc
          .agg(mean="mean", std=lambda x: x.std(ddof=1), n="count").reset_index())
    g.to_csv(f"{RES}/F3_tacc_vs_window.csv", index=False)
    print(g.round(1).to_string(index=False))

    fig, ax = plt.subplots(figsize=(5.4, 3.7))
    w = np.array(sorted(c.window_min.unique()))
    ax.plot([0, w.max() + 2], [0, w.max() + 2], color=INK2, lw=1.2, ls=(0, (5, 3)), zorder=1)
    ax.text(w.max() * 0.80, w.max() * 0.80 - 1.4, "T_acc = W", color=INK2, fontsize=9,
            rotation=38, ha="center", va="top")
    for rec, col, off in [("resume", BLUE, 0), ("repair", ORANGE, 0)]:
        d = g[g.recovery == rec].sort_values("window_min")
        ax.errorbar(d.window_min + off, d["mean"] / 60, yerr=d["std"].fillna(0) / 60,
                    color=col, lw=2, marker="o", ms=7, mec="white", mew=1.5,
                    capsize=4, elinewidth=1.5, zorder=3)
    last = g[(g.recovery == "resume") & (g.window_min == w.max())].iloc[0]
    ax.annotate(f"{last['mean']:.0f} s ± {last['std']:.0f}\nnot 1800 s", xy=(w.max(), last["mean"] / 60),
                xytext=(w.max() - 14.5, last["mean"] / 60 - 5.2), fontsize=8.5, color=INK2,
                arrowprops=dict(arrowstyle="-", color=INK2, lw=0.8), ha="left", va="center")
    ax.set_xticks(w); ax.set_xlim(0, w.max() + 2); ax.set_ylim(0, w.max() + 2)
    ax.set_xlabel("window length W (minutes)")
    ax.set_ylabel("T_acc, minutes after burst end")
    ax.set_title("T_acc against window length (5 seeds, mean ± std)", loc="left", fontsize=10.5)
    from matplotlib.lines import Line2D
    ax.legend([Line2D([0], [0], color=BLUE, lw=2, marker="o", mec="white"),
               Line2D([0], [0], color=ORANGE, lw=2, marker="o", mec="white")],
              ["resume (no recovery)", "repair (replay at 60 s)"], frameon=False, loc="upper left")
    ax.text(0, -0.24, "NYC 2024-01-15 10:00, 5x step burst for 2 min, capacity 3x normal, random shedding",
            transform=ax.transAxes, fontsize=7.5, color=INK2)
    fig.tight_layout()
    fig.savefig(f"{FIG}/F3_tacc_vs_window.png"); plt.close(fig)
    print("  saved figures/F3_tacc_vs_window.png")


def f7():
    """F7: simulated and measured relative-error curves for random shedding, seed 42, resume.
    Measured series = results/flink_error_random.csv (written by T6); simulated = simulate.run()."""
    print("F7  simulated vs measured error curve, random shedding")
    if not need(f"{RES}/flink_error_random.csv", "data/processed/nyc_events.parquet"):
        return
    from simulate import CFG, run
    r = run({**CFG, "shedding": "random", "recovery": "resume"})
    sim = r["err"]; b1 = r["burst_end"]
    meas = pd.read_csv(f"{RES}/flink_error_random.csv", parse_dates=["window_end"]).set_index("window_end").relative_error
    sim.rename("relative_error").rename_axis("window_end").reset_index().to_csv(f"{RES}/F7_sim_error_random.csv", index=False)
    fig, ax = plt.subplots(figsize=(5.6, 3.7))
    for ser, col, lab in [(sim, BLUE, "simulator"), (meas, ORANGE, "Flink (measured)")]:
        ax.plot((ser.index - b1).total_seconds() / 60, ser.values, color=col, lw=2, label=lab)
    ax.axvline(0, color=INK2, lw=0.8, ls=(0, (4, 3))); ax.axhline(CFG["tau"], color=INK2, lw=0.8, ls=":")
    ax.text(0.3, CFG["tau"] + 0.004, "tau = 5%", fontsize=8, color=INK2)
    ax.text(0.3, ax.get_ylim()[1] * 0.93, "burst end", fontsize=8, color=INK2)
    ax.set_xlim(-12, 25); ax.set_xlabel("minutes after burst end"); ax.set_ylabel("relative error (top-20 keys)")
    ax.set_title("Window error after load shedding: simulated and measured", loc="left", fontsize=10.5)
    ax.legend(frameon=False)
    ax.text(0, -0.24, "NYC 2024-01-15 10:00, 5x step burst, random shedding, seed 42, recovery = resume",
            transform=ax.transAxes, fontsize=7.5, color=INK2)
    fig.tight_layout(); fig.savefig(f"{FIG}/F7_sim_vs_flink_error_random.png"); plt.close(fig)
    print("  saved figures/F7_sim_vs_flink_error_random.png")


def f5():
    """F5: p95 latency and relative error after a spike burst, one time axis, two panels.
    The simulator's per-second p95 series and per-window error series are not in the grid
    CSVs, so they are regenerated with simulate.run() and saved to results/F5_series.csv."""
    print("F5  latency and error after a spike burst (simulate.run, seed 42)")
    if not need("data/processed/nyc_events.parquet"):
        return
    from simulate import CFG, run
    cfg = {**CFG, "burst_shape": "spike", "burst_mult": 4.0, "shedding": "random",
           "recovery": "resume", "seed": 42}
    r = run(cfg)
    b1, sla, tau = r["burst_end"], cfg["sla_s"], cfg["tau"]
    lat = r["p95"]; err = r["err"]
    xl = (lat.index - b1).total_seconds() / 60
    xe = (err.index - b1).total_seconds() / 60
    keep = lambda x: (x >= -7) & (x <= 15)
    ser = pd.concat([
        pd.DataFrame({"kind": "p95_latency_s", "t_rel_s": (xl[keep(xl)] * 60).round(0), "value": lat.values[keep(xl)]}),
        pd.DataFrame({"kind": "relative_error", "t_rel_s": (xe[keep(xe)] * 60).round(0), "value": err.values[keep(xe)]})])
    ser.to_csv(f"{RES}/F5_series.csv", index=False)
    during = lat[(lat.index >= b1 - pd.Timedelta(minutes=cfg["burst_len_min"])) & (lat.index < b1)]
    print(f"  T_perf {r['T_perf']:.0f} s   T_acc {r['T_acc']:.0f} s   peak p95 {during.max():.2f} s   "
          f"seconds over SLA during burst {int((during > sla).sum())} of {len(during)}")

    fig, (a1, a2) = plt.subplots(2, 1, figsize=(5.8, 5.2), sharex=True,
                                 gridspec_kw={"hspace": 0.16, "height_ratios": [1, 1]})
    for a in (a1, a2):
        a.axvspan(-cfg["burst_len_min"], 0, color="#efefef", zorder=0)
        a.set_xlim(-7, 15)
    a1.plot(xl[keep(xl)], lat.values[keep(xl)], color=BLUE, lw=1.8)
    a1.axhline(sla, color=INK2, lw=1.1, ls=(0, (5, 3)))
    a1.text(14.8, sla, f"SLA {sla:.0f} s", ha="right", va="bottom", fontsize=8.5, color=INK2)
    a1.set_ylim(0, max(5, float(during.max()) * 1.18))
    a1.set_ylabel("p95 latency (s)")
    from matplotlib.ticker import MultipleLocator
    a2.xaxis.set_major_locator(MultipleLocator(2))
    a1.text(-6.8, float(during.max()) * 0.93, f"over the SLA for\n{int((during > sla).sum())} of the {len(during)} burst\nseconds",
            ha="left", va="top", fontsize=8.5, color=INK)
    a1.text(-1.0, a1.get_ylim()[1] * 0.97, "burst", ha="center", va="top", fontsize=8.5, color=INK2)
    tp = r["T_perf"] / 60
    a1.axvline(tp, color=INK, lw=1, ls=":")
    a1.annotate(f"latency back under SLA\nT_perf = {r['T_perf']:.0f} s", xy=(tp, sla * 0.5), xytext=(1.0, a1.get_ylim()[1] * 0.62),
                fontsize=8.5, color=INK, va="center",
                arrowprops=dict(arrowstyle="-", color=INK2, lw=0.8))

    a2.plot(xe[keep(xe)], err.values[keep(xe)] * 100, color=ORANGE, lw=1.8, marker="o", ms=3.2, mec="white", mew=0.6)
    a2.axhline(tau * 100, color=INK2, lw=1.1, ls=(0, (5, 3)))
    a2.text(14.8, tau * 100 + 0.6, f"tau {tau * 100:.0f}%", ha="right", va="bottom", fontsize=8.5, color=INK2)
    a2.set_ylim(0, max(25, float(err.max()) * 100 * 1.15))
    a2.set_ylabel("relative error (%)")
    ta = r["T_acc"] / 60
    a2.axvline(ta, color=INK, lw=1, ls=":")
    a2.annotate(f"error back under tau\nT_acc = {r['T_acc']:.0f} s", xy=(ta, tau * 100 * 0.5), xytext=(ta - 2.4, 9.6),
                fontsize=8.5, color=INK, va="center", ha="right", arrowprops=dict(arrowstyle="-", color=INK2, lw=0.8))
    a2.set_xlabel("minutes after burst end")
    a1.set_title("Spike burst: p95 latency and relative error (4x, seed 42)", loc="left", fontsize=10.5)
    # the gap between the two crossings, drawn across the lower panel
    yb = a2.get_ylim()[1] * 0.90
    a2.annotate("", xy=(ta, yb), xytext=(tp, yb), arrowprops=dict(arrowstyle="<->", color=INK, lw=1.1))
    a2.text((tp + ta) / 2, yb + 0.5, f"{r['T_acc'] - r['T_perf']:.0f} s", ha="center", va="bottom", fontsize=9, color=INK)
    fig.text(0.12, 0.012, "NYC 2024-01-15 10:00, spike 4x for 2 min, random shedding, no recovery.\n"
             "One seed (42); 4 of the 5 seeds in grid_B.csv give T_perf 0, the 5th gives 21 s.", fontsize=7.4, color=INK2)
    fig.subplots_adjust(left=0.12, right=0.97, top=0.94, bottom=0.15)
    fig.savefig(f"{FIG}/F5_spike_latency_vs_error.png"); plt.close(fig)
    print("  saved figures/F5_spike_latency_vs_error.png")


SECTIONS = {"T1": t1, "T2": t2, "T5": t5, "T6": t6, "T6S": t6_short, "F3": f3, "F5": f5, "F7": f7}

if __name__ == "__main__":
    for name in (sys.argv[1:] or list(SECTIONS)):
        SECTIONS[name](); print()
