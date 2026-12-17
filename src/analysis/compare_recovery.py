import pandas as pd, numpy as np, matplotlib.pyplot as plt, os
from simulate import CFG, run

SHED = "random"          # hold the shedding strategy fixed, vary the recovery

if __name__ == "__main__":
    pd.set_option("display.width", 200); pd.set_option("display.max_columns", 20)
    os.makedirs("figures", exist_ok=True)

    rows, runs = [], {}
    for rec in ["resume", "hold", "repair", "rebuild"]:
        r = run({**CFG, "shedding": SHED, "recovery": rec})
        runs[rec] = r
        replayed = {"repair": r["dropped"],            # only the lost events
                    "rebuild": r["window_events"]      # the whole window, recomputed
                    }.get(rec, 0)
        rows.append(dict(recovery=rec, T_acc=r["T_acc"], T_perf=r["T_perf"], ratio=r["ratio"],
                         peak_err=r["peak_err"], area=r["area"],
                         dropped=r["dropped"], replayed=replayed,
                         extra_worker_s=round(replayed / r["cap_s"], 1)))

    t = pd.DataFrame(rows).set_index("recovery")
    base = t.loc["resume", "T_acc"]
    t["T_acc_saved_s"] = base - t["T_acc"]
    t["cost_per_s_saved"] = (t.extra_worker_s / t.T_acc_saved_s.replace(0, np.nan)).round(2)

    print(f"shedding={SHED}  window={CFG['window_min']}min  "
          f"burst={CFG['burst_mult']}x for {CFG['burst_len_min']}min  "
          f"hold={CFG['hold_s']}s@{CFG['hold_keep']}  "
          f"repair={CFG['repair_s']}s  rebuild={CFG['rebuild_s']}s\n")
    print(t.round(3))
    print("\nextra_worker_s = replayed events / capacity (seconds of one worker's throughput)")

    plt.figure(figsize=(11, 4))
    for rec, r in runs.items():
        x = (r["err"].index - r["burst_end"]).total_seconds() / 60
        plt.plot(x, r["err"] * 100, label=rec, lw=1.4)
    plt.axvline(0, color="k", lw=0.8, ls="--")
    plt.axhline(CFG["tau"] * 100, color="r", lw=0.8, ls=":", label="tau = 5%")
    plt.xlabel("minutes after burst end"); plt.ylabel("relative error (%)")
    plt.title(f"Repaying accuracy debt: recovery strategies (shedding = {SHED})")
    plt.legend(); plt.tight_layout()
    plt.savefig("figures/sim_recovery.png", dpi=150)
    print("Saved figures/sim_recovery.png")