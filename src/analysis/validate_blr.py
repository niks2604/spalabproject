import pandas as pd, numpy as np, matplotlib.pyplot as plt, os
os.makedirs("figures", exist_ok=True)

real = pd.read_csv("data/raw/Banglore_traffic_Dataset.csv")
real["Date"] = pd.to_datetime(real["Date"])
ev = pd.read_parquet("data/synthetic/blr_events.parquet")

print("Events:", len(ev), "| priority share:", round(ev.priority.mean(), 3))

# 1. per-road share, real vs synthetic
r = real.groupby("Road/Intersection Name")["Traffic Volume"].sum()
s = ev.groupby("road").size()
cmp = pd.DataFrame({"real_share": r / r.sum(), "synth_share": s / s.sum()})
cmp["abs_diff"] = (cmp.real_share - cmp.synth_share).abs()
print("\nPer-road share (max abs diff: %.4f)" % cmp.abs_diff.max())
print(cmp.round(4).sort_values("real_share", ascending=False))

# 2. daily totals, real (scaled) vs synthetic
rd = real.groupby("Date")["Traffic Volume"].sum() * 0.01
sd = ev.groupby(ev.event_time.dt.floor("D")).size()
d = pd.concat([rd, sd], axis=1, keys=["real_scaled", "synth"]).dropna()
print("\nDaily totals correlation:", round(d.real_scaled.corr(d.synth), 4),
      "| mean abs % diff:", round((abs(d.real_scaled - d.synth) / d.real_scaled).mean() * 100, 2))

# 3. events per hour of day
fig, ax = plt.subplots(1, 3, figsize=(15, 3.5))
ev.groupby(ev.event_time.dt.hour).size().plot(kind="bar", ax=ax[0], title="Synthetic events by hour")
cmp[["real_share", "synth_share"]].plot(kind="barh", ax=ax[1], title="Per-road share")
d.plot(ax=ax[2], title="Daily total: real (scaled) vs synthetic", lw=0.8)
plt.tight_layout(); plt.savefig("figures/blr_synthetic_validation.png", dpi=150)
print("\nSaved figures/blr_synthetic_validation.png")