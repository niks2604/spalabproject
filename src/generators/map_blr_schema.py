import pandas as pd

ev = pd.read_parquet("data/synthetic/blr_events.parquet")

out = pd.DataFrame({
    "event_time": ev.event_time,
    "key": ev.road,                       # road / junction
    "value": ev.speed,
    "priority": ev.priority,
    "arrival_delay_s": ev.arrival_delay_s,
})

share = out.priority.mean()
print("Priority share (incident days):", round(share, 3))
if share > 0.6:
    cut = out.value.quantile(0.25)
    out["priority"] = (out.value <= cut).astype(int)
    print("Too many priority events, switched to slow-speed rule (speed <= %.1f). New share: %.3f"
          % (cut, out.priority.mean()))

out.to_parquet("data/processed/blr_events.parquet", index=False)
print(len(out), "events written")
print(out.head())