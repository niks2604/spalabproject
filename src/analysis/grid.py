import pandas as pd, numpy as np, matplotlib.pyplot as plt, os, time, itertools, sys
from simulate import CFG, run

SEEDS = [42, 43, 44, 45, 46]


def sweep(name, grid, fixed=None):
    """grid: dict of parameter -> list of values. Runs every combination x every seed."""
    fixed = fixed or {}
    keys, vals = list(grid), list(grid.values())
    combos = list(itertools.product(*vals))
    rows, total, t0 = [], len(combos) * len(SEEDS), time.time()
    for i, combo in enumerate(itertools.product(*vals)):
        cfg_part = dict(zip(keys, combo))
        for sd in SEEDS:
            r = run({**CFG, **fixed, **cfg_part, "seed": sd})
            rows.append(cfg_part | {"seed": sd, "T_acc": r["T_acc"], "T_perf": r["T_perf"],
                                    "ratio": r["ratio"], "peak_err": r["peak_err"],
                                    "area": r["area"], "dropped": r["dropped"],
                                    "window_events": r["window_events"]})
        done = (i + 1) * len(SEEDS)
        sys.stdout.write(f"\r  {name}: {done}/{total} runs  ({time.time()-t0:.0f}s)")
        sys.stdout.flush()
    print()
    df = pd.DataFrame(rows)
    df.to_csv(f"results/grid_{name}.csv", index=False)
    return df


def summarise(df, by, cols=("T_acc", "T_perf", "ratio", "area")):
    g = df.groupby(list(by))[list(cols)].agg(["mean", "std"])
    return g.round(2)


if __name__ == "__main__":
    pd.set_option("display.width", 220); pd.set_option("display.max_columns", 30)
    os.makedirs("results", exist_ok=True); os.makedirs("figures", exist_ok=True)

    print("Sweep A: shedding x recovery")
    a = sweep("A", {"shedding": ["backpressure", "random", "reweight", "ratelimit", "value"],
                    "recovery": ["resume", "hold", "repair", "rebuild"]})
    print(summarise(a, ["shedding", "recovery"]), "\n")

    print("Sweep B: burst shape x magnitude")
    b = sweep("B", {"burst_shape": ["step", "spike", "sawtooth", "ramp"],
                    "burst_mult": [4.0, 6.0, 10.0],
                    "recovery": ["resume", "repair"]},
              fixed={"shedding": "random"})
    print(summarise(b, ["burst_shape", "burst_mult", "recovery"]), "\n")

    print("Sweep C: window length")
    c = sweep("C", {"window_min": [5, 10, 30],
                    "recovery": ["resume", "repair"]},
              fixed={"shedding": "random"})
    print(summarise(c, ["window_min", "recovery"]), "\n")

    # headline figure: T_acc vs window length, which should track the window
    m = c[c.recovery == "resume"].groupby("window_min")["T_acc"]
    plt.figure(figsize=(6, 4))
    plt.errorbar(m.mean().index, m.mean().values / 60, yerr=m.std().values / 60,
                 marker="o", capsize=4, label="resume")
    m2 = c[c.recovery == "repair"].groupby("window_min")["T_acc"]
    plt.errorbar(m2.mean().index, m2.mean().values / 60, yerr=m2.std().values / 60,
                 marker="s", capsize=4, label="repair")
    plt.plot([5, 30], [5, 30], "k:", lw=0.8, label="y = window length")
    plt.xlabel("window length (min)"); plt.ylabel("T_acc (min)")
    plt.title("Accuracy debt tracks the window length"); plt.legend()
    plt.tight_layout(); plt.savefig("figures/grid_window.png", dpi=150)
    print("Saved results/grid_{A,B,C}.csv and figures/grid_window.png")