"""Spike bursts: T_perf (measured from burst END) versus latency DURING the burst.

T_perf = 0 means p95 latency was already under the SLA when the burst ended; it says
nothing about whether the SLA was breached during the burst. This records both.
Run from the project root:  python src/analysis/spike_check.py -> results/spike_burst_latency.csv
"""
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import pandas as pd
from simulate import CFG, run
import grid

t0 = pd.Timestamp(CFG["start"]); b0 = t0 + pd.Timedelta(minutes=CFG["burst_at_min"])
b1 = b0 + pd.Timedelta(minutes=CFG["burst_len_min"])
rows = []
for mult in [4.0, 5.0, 6.0, 10.0]:
    for sd in grid.SEEDS:
        r = run({**CFG, "burst_shape": "spike", "burst_mult": mult, "shedding": "random",
                 "recovery": "resume", "seed": sd})
        p = r["p95"]; d = p[(p.index >= b0) & (p.index < b1)]
        rows.append(dict(burst_mult=mult, seed=sd, T_acc=r["T_acc"], T_perf=r["T_perf"],
                         max_p95_in_burst_s=round(float(d.max()), 2),
                         seconds_over_sla_in_burst=int((d > CFG["sla_s"]).sum()),
                         burst_seconds=len(d)))
df = pd.DataFrame(rows); df.to_csv("results/spike_burst_latency.csv", index=False)
print(df.groupby("burst_mult").agg(T_perf=("T_perf", list), max_p95=("max_p95_in_burst_s", list),
                                   s_over=("seconds_over_sla_in_burst", list)).to_string())
