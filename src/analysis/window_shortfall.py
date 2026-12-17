"""Why T_acc tracks, but is not exactly equal to, the window length.

For each window length W and slide, per seed: T_acc, the fraction of the window the
dropped events make up at burst end (hole_frac), the peak error, and the error one slide
before the hole has fully scrolled out of the window. Run from the project root:
    python src/analysis/window_shortfall.py  -> results/window_shortfall.csv
"""
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import numpy as np, pandas as pd
from simulate import CFG, run
import grid

t0 = pd.Timestamp(CFG["start"])
b1 = t0 + pd.Timedelta(minutes=CFG["burst_at_min"] + CFG["burst_len_min"])
rows = []
for W in [5, 10, 30]:
    for slide in [1.0, 0.25]:
        for sd in grid.SEEDS:
            r = run({**CFG, "window_min": W, "slide_min": slide, "shedding": "random",
                     "recovery": "resume", "seed": sd})
            e = r["err"]
            t_before = b1 + pd.Timedelta(minutes=W) - pd.Timedelta(minutes=slide)
            rows.append(dict(window_min=W, slide_s=int(slide * 60), seed=sd, T_acc=r["T_acc"],
                             shortfall_s=W * 60 - r["T_acc"], dropped=r["dropped"],
                             window_events=r["window_events"],
                             hole_frac=round(r["dropped"] / r["window_events"], 3),
                             peak_err=round(r["peak_err"], 3),
                             err_one_slide_before_full_scroll=round(float(e.loc[t_before]), 4)))
df = pd.DataFrame(rows); df.to_csv("results/window_shortfall.csv", index=False)
g = df.groupby(["window_min", "slide_s"]).agg(
    T_acc=("T_acc", list), shortfall_mean=("shortfall_s", "mean"), hole_frac=("hole_frac", "mean"),
    peak=("peak_err", "mean"), err_before=("err_one_slide_before_full_scroll", "mean"))
print(g.round(3).to_string())
