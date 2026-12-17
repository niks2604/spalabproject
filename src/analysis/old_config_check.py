"""Recovery cost under the ORIGINAL Phase I configuration, to settle where the old
CLAUDE.md figures (464 worker-s, 3.7x) came from: start=None (the first event,
2024-01-01), capacity_mult=1.5, bucket_s=5. Replicates compare_recovery.py's arithmetic
without overwriting its figure. Run from the project root:
    python src/analysis/old_config_check.py -> results/old_config_repair_cost.csv
"""
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import numpy as np, pandas as pd
from simulate import CFG, run

cfg = {**CFG, "start": None, "capacity_mult": 1.5, "bucket_s": 5, "shedding": "random"}
rows = []
for rec in ["resume", "hold", "repair", "rebuild"]:
    r = run({**cfg, "recovery": rec})
    replayed = {"repair": r["dropped"], "rebuild": r["window_events"]}.get(rec, 0)
    rows.append(dict(recovery=rec, events=r["n"], capacity_per_s=r["cap_s"], T_acc=r["T_acc"],
                     T_perf=r["T_perf"], peak_err=round(r["peak_err"], 3), dropped=r["dropped"],
                     replayed=replayed, extra_worker_s=round(replayed / r["cap_s"], 1)))
t = pd.DataFrame(rows)
t["T_acc_saved_s"] = t.T_acc.iloc[0] - t.T_acc
t["cost_per_s_saved"] = (t.extra_worker_s / t.T_acc_saved_s.replace(0, np.nan)).round(2)
t.to_csv("results/old_config_repair_cost.csv", index=False)
print(t.to_string(index=False))
c = t.set_index("recovery").cost_per_s_saved
print("rebuild/repair efficiency ratio:", round(c["rebuild"] / c["repair"], 1))
