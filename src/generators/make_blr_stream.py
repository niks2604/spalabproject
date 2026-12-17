import numpy as np, pandas as pd

START = "2023-06-05"     # a Monday
DAYS = 7
SCALE = 1.0              # full vehicle counts, so the stream is dense enough to overload
SEED = 42
rng = np.random.default_rng(SEED)

df = pd.read_csv("data/raw/Banglore_traffic_Dataset.csv")
df["Date"] = pd.to_datetime(df["Date"])

t0 = pd.Timestamp(START)
t1 = t0 + pd.Timedelta(days=DAYS)
df = df[(df.Date >= t0) & (df.Date < t1)]
print(f"{len(df)} road-days between {t0.date()} and {t1.date()}, "
      f"{df['Road/Intersection Name'].nunique()} roads")
assert len(df) > 0, "No rows in that date range. Pick another START."

hours = np.arange(24)

def hourly_weights(cong):
    # two rush-hour peaks (9am, 6pm); higher congestion sharpens them
    a = 1 + 4 * (cong / 100)
    w = 0.3 + a * (np.exp(-(hours - 9) ** 2 / 4.5) + np.exp(-(hours - 18) ** 2 / 4.5))
    return w / w.sum()

chunks = []
for r in df.itertuples(index=False):
    n = int(round(getattr(r, "_3") if False else r[df.columns.get_loc("Traffic Volume")] * SCALE))
    if n <= 0:
        continue
    cong = r[df.columns.get_loc("Congestion Level")]
    h = rng.choice(hours, size=n, p=hourly_weights(cong))
    secs = rng.integers(0, 3600, size=n)
    day = r[df.columns.get_loc("Date")]
    chunks.append(pd.DataFrame({
        "event_time": day + pd.to_timedelta(h * 3600 + secs, unit="s"),
        "key": r[df.columns.get_loc("Road/Intersection Name")],
        "value": np.clip(rng.normal(r[df.columns.get_loc("Average Speed")], 5, n), 5, 120).round(1),
    }))

ev = pd.concat(chunks, ignore_index=True).sort_values("event_time").reset_index(drop=True)

cut = ev.value.quantile(0.25)                      # slow-moving traffic is the priority class
ev["priority"] = (ev.value <= cut).astype(int)
ev["arrival_delay_s"] = rng.integers(0, 31, size=len(ev))

ev.to_parquet("data/processed/blr_events.parquet", index=False)

per_s = len(ev) / ((ev.event_time.max() - ev.event_time.min()).total_seconds())
print(f"\n{len(ev)} events written  |  mean rate {per_s:.2f}/s  "
      f"|  priority share {ev.priority.mean():.3f} (speed <= {cut:.1f})")
print(ev.head())
print("\nEvents per road:"); print(ev.key.value_counts())