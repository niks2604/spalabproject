"""Drain a job's output topic into a CSV on the host.

    python src/flink/collect.py --topic flink_truth --out results/flink_truth.csv
"""
import argparse, time
import pandas as pd
from confluent_kafka import Consumer, TopicPartition

COLS = ["window_end_ms", "key", "count", "weighted", "max_produce_wall_ms", "emit_wall_ms"]

ap = argparse.ArgumentParser()
ap.add_argument("--topic", required=True)
ap.add_argument("--out", required=True)
ap.add_argument("--bootstrap", default="localhost:9092")
ap.add_argument("--idle", type=int, default=8, help="stop after this many silent seconds")
args = ap.parse_args()

c = Consumer({"bootstrap.servers": args.bootstrap, "group.id": f"collect-{time.time_ns()}",
              "auto.offset.reset": "earliest", "enable.auto.commit": False})
c.assign([TopicPartition(args.topic, 0, 0)])
rows, idle = [], 0
while idle < args.idle:
    m = c.poll(1.0)
    if m is None or m.error():
        idle += 1
        continue
    idle = 0
    rows.append(m.value().decode().split(","))
c.close()
df = pd.DataFrame(rows, columns=COLS).astype(
    {"window_end_ms": "int64", "count": "int64", "weighted": "float64",
     "max_produce_wall_ms": "int64", "emit_wall_ms": "int64"})
df.insert(0, "window_end", pd.to_datetime(df.window_end_ms, unit="ms"))
df.sort_values(["window_end", "key"]).to_csv(args.out, index=False)
print(f"{len(df)} rows -> {args.out}")
