import pandas as pd, matplotlib.pyplot as plt, os
from simulate import CFG, run

# 13:00-15:00 sits in the flat trough between the 9am and 6pm peaks,
# so the background rate is roughly stationary. 16 roads, so top_k = 16.
BLR = {**CFG, "dataset": "data/processed/blr_events.parquet",
       "start": "2023-06-05 13:00", "top_k": 16}

if __name__ == "__main__":
    pd.set_option("display.width", 200); pd.set_option("display.max_columns", 20)
    os.makedirs("figures", exist_ok=True)

    runs, rows = {}, []
    for s in ["backpressure", "random", "reweight", "ratelimit", "value"]:
        r = run({**BLR, "shedding": s})
        runs[s] = r
        rows.append({k: r[k] for k in
                     ["T_acc", "T_perf", "ratio", "peak_err", "area", "dropped",
                      "base_err", "base_p95"]} | {"shedding": s})

    g = runs["random"]
    print(f"BENGALURU  start={BLR['start']}  events={g['n']}  capacity={g['cap_s']}/s  "
          f"window={BLR['window_min']}min  burst={BLR['burst_mult']}x "
          f"{BLR['burst_shape']} for {BLR['burst_len_min']}min\n")
    print(pd.DataFrame(rows).set_index("shedding").round(3))
    print(f"\nbase_err wants ~0; base_p95 must be well under sla_s ({BLR['sla_s']}s).")

    plt.figure(figsize=(11, 4))
    for s, r in runs.items():
        x = (r["err"].index - r["burst_end"]).total_seconds() / 60
        plt.plot(x, r["err"] * 100, label=s, lw=1.4)
    plt.axvline(0, color="k", lw=0.8, ls="--")
    plt.axhline(BLR["tau"] * 100, color="r", lw=0.8, ls=":", label="tau = 5%")
    plt.xlabel("minutes after burst end"); plt.ylabel("relative error (%)")
    plt.title("Bengaluru traffic: accuracy debt by shedding strategy")
    plt.legend(); plt.tight_layout()
    plt.savefig("figures/blr_shedding.png", dpi=150)
    print("Saved figures/blr_shedding.png")