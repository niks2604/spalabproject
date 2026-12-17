import pandas as pd, numpy as np

SEED = 42
rng = np.random.default_rng(SEED)

df = pd.read_parquet("data/raw/yellow_tripdata_2024-01.parquet")
n0 = len(df)

df["event_time"] = pd.to_datetime(df["tpep_pickup_datetime"])
start = pd.Timestamp("2024-01-01")
end = start + pd.offsets.MonthBegin(1)

# same cleaning rules as the EDA
df = df[(df.event_time >= start) & (df.event_time < end)]
df = df[(df.fare_amount > 0) & (df.trip_distance > 0) & (df.trip_distance < 100)]
df = df.dropna(subset=["PULocationID"]).drop_duplicates()
df = df.sort_values("event_time").reset_index(drop=True)

# common stream schema (the Bengaluru stream will be mapped to the same names)
fare_cut = df.fare_amount.quantile(0.75)
ev = pd.DataFrame({
    "event_time": df.event_time,
    "key": df.PULocationID.astype(int).astype(str),       # pickup zone
    "value": df.fare_amount.astype(float),                # aggregated value
    "priority": (df.fare_amount >= fare_cut).astype(int), # high-fare trips, used by value-based shedding
    "arrival_delay_s": rng.integers(0, 31, size=len(df)), # simulated out-of-order delay, 0 to 30 s
})

ev.to_parquet("data/processed/nyc_events.parquet", index=False)

per_min = ev.set_index("event_time").resample("1min").size()
print(f"Kept {len(ev)} of {n0} rows ({len(ev)/n0:.1%})")
print(ev.head())
print("\nPriority share:", round(ev.priority.mean(), 3), "(fare cut-off: %.2f)" % fare_cut)
print("Zones:", ev.key.nunique())
print("Mean/min: %.1f | Peak/min: %d | Peak-to-mean: %.2f" % (per_min.mean(), per_min.max(), per_min.max() / per_min.mean()))
print("\nTop 5 zones by trips:")
print(ev.key.value_counts().head())