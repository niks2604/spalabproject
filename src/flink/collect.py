"""Drain a Kafka output topic into a CSV on the host.

    python src/flink/collect.py --topic flink_truth --out results/flink_truth.csv
    python src/flink/collect.py --topic x_ev --out results/ev.csv --kind events
"""
import argparse, time
import pandas as pd
from confluent_kafka import Consumer, TopicPartition

KINDS = {
    "windows": (["window_end_ms", "key", "count", "weighted", "max_produce_wall_ms", "emit_wall_ms"],
                {"window_end_ms": "int64", "count": "int64", "weighted": "float64",
                 "max_produce_wall_ms": "int64", "emit_wall_ms": "int64"}),
    "events": (["seq", "event_time_ms", "key", "admitted", "weight", "lat_ms"],
               {"seq": "int64", "event_time_ms": "int64", "admitted": "int64",
                "weight": "float64", "lat_ms": "int64"}),
}


def drain(topic, bootstrap="localhost:9092", idle=8):
    c = Consumer({"bootstrap.servers": bootstrap, "group.id": f"collect-{time.time_ns()}",
                  "auto.offset.reset": "earliest", "enable.auto.commit": False})
    c.assign([TopicPartition(topic, 0, 0)])
    rows, quiet = [], 0
    while quiet < idle:
        m = c.poll(1.0)
        if m is None or m.error():
            quiet += 1
            continue
        quiet = 0
        rows.append(m.value().decode().split(","))
    c.close()
    return rows


def collect(topic, out, kind="windows", bootstrap="localhost:9092", idle=8):
    cols, types = KINDS[kind]
    df = pd.DataFrame(drain(topic, bootstrap, idle), columns=cols).astype(types)
    if kind == "windows":
        df.insert(0, "window_end", pd.to_datetime(df.window_end_ms, unit="ms"))
        df = df.sort_values(["window_end", "key"])
    else:
        df = df.sort_values("seq")
    df.to_csv(out, index=False)
    print(f"{len(df)} rows -> {out}")
    return df


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--topic", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--kind", default="windows", choices=list(KINDS))
    ap.add_argument("--bootstrap", default="localhost:9092")
    ap.add_argument("--idle", type=int, default=8, help="stop after this many silent seconds")
    a = ap.parse_args()
    collect(a.topic, a.out, a.kind, a.bootstrap, a.idle)
