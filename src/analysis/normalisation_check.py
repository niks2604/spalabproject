"""Evidence for the inject_burst load normalisation: with and without it, per shape.

Runs simulate.run() with the CURRENT inject_burst ("with") and with the pre-normalisation
version ("without", defined here; simulate.py is not modified). Run from the project root:
    python src/analysis/normalisation_check.py   -> results/normalisation_check.csv
"""
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import numpy as np, pandas as pd
import simulate as S
import grid

with_norm = S.inject_burst


def without_norm(ev, b0, b1, mult, rng, shape="step"):
    """inject_burst exactly as it was before the normalisation line was added."""
    ev = ev.copy(); ev["synthetic"] = False
    base = ev[(ev.event_time >= b0) & (ev.event_time < b1)]
    if mult <= 1 or len(base) == 0:
        return ev
    excess = np.clip(S.burst_profile(shape, mult) - 1.0, 0, None)
    n = int(round(len(base) * excess.mean()))
    if n <= 0:
        return ev
    bins = rng.choice(len(excess), size=n, p=excess / excess.sum())
    span = (b1 - b0).total_seconds(); offs = (bins + rng.random(n)) / len(excess) * span
    extra = base.sample(n, replace=True, random_state=int(rng.integers(1e9))).copy()
    extra["event_time"] = b0 + pd.to_timedelta(offs, unit="s"); extra["synthetic"] = True
    return pd.concat([ev, extra], ignore_index=True).sort_values("event_time").reset_index(drop=True)


rows = []
for label, fn in [("without", without_norm), ("with", with_norm)]:
    S.inject_burst = fn
    for shape in ["step", "ramp", "spike", "sawtooth"]:
        for seed in grid.SEEDS:
            r = S.run({**S.CFG, "burst_shape": shape, "shedding": "random", "seed": seed})
            rows.append(dict(normalisation=label, shape=shape, seed=seed,
                             extra_events=r["n"] - (len(S.load_slice(S.CFG["dataset"], S.CFG["hours"], S.CFG["start"])[0])),
                             T_acc=r["T_acc"], T_perf=r["T_perf"], peak_err=r["peak_err"], dropped=r["dropped"]))
S.inject_burst = with_norm
df = pd.DataFrame(rows)
df.to_csv("results/normalisation_check.csv", index=False)
g = df.groupby(["shape", "normalisation"]).agg(
    extra=("extra_events", "mean"), T_acc=("T_acc", lambda x: list(x.astype(int))),
    T_perf=("T_perf", lambda x: list(x)), peak=("peak_err", "mean"))
print(g.round(3).to_string())
