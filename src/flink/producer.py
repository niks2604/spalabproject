"""Replay the simulator's event stream (real slice + injected burst) into Kafka.

Runs on the HOST. The burst comes from simulate.inject_burst, imported, never
reimplemented, so the Kafka stream is the same stream the simulator saw.

    python src/flink/producer.py --reset --accel 60
    python src/flink/producer.py --verify
"""
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "analysis"))

import argparse, json, time
import numpy as np, pandas as pd
from confluent_kafka import Producer, Consumer, TopicPartition
from confluent_kafka.admin import AdminClient, NewTopic
from profiles import PROFILES
from simulate import CFG, load_slice, inject_burst, burst_profile  # noqa: F401

EPOCH = pd.Timestamp("1970-01-01")


def to_ms(ts):
    return int((ts - EPOCH) // pd.Timedelta(milliseconds=1))


def build_stream(cfg):
    """The exact stream simulate.run() builds before shedding (same RNG order)."""
    rng = np.random.default_rng(cfg["seed"])
    ev, t0, t1 = load_slice(cfg["dataset"], cfg["hours"], cfg["start"])
    b0 = t0 + pd.Timedelta(minutes=cfg["burst_at_min"])
    b1 = b0 + pd.Timedelta(minutes=cfg["burst_len_min"])
    ev = inject_burst(ev, b0, b1, cfg["burst_mult"], rng, cfg["burst_shape"])
    return ev.sort_values("event_time", kind="stable").reset_index(drop=True), t0, b0, b1


def reset_topic(admin, topic):
    if topic in admin.list_topics(timeout=10).topics:
        for f in admin.delete_topics([topic]).values():
            f.result()
        for _ in range(50):                      # wait until it is really gone
            if topic not in admin.list_topics(timeout=10).topics:
                break
            time.sleep(0.2)
    # Flink's sink stamps records with EVENT time (2024). Under CreateTime + 7-day retention
    # Kafka rolls a segment per append and deletes it as expired, silently losing output.
    # Broker-assigned timestamps and no time-based retention keep everything.
    cfg = {"message.timestamp.type": "LogAppendTime", "retention.ms": "-1"}
    for f in admin.create_topics([NewTopic(topic, num_partitions=1, replication_factor=1, config=cfg)]).values():
        f.result()
    time.sleep(1)


def topic_size(bootstrap, topic):
    c = Consumer({"bootstrap.servers": bootstrap, "group.id": "size-probe"})
    try:
        lo, hi = c.get_watermark_offsets(TopicPartition(topic, 0), timeout=10)
    except Exception:
        lo = hi = 0
    c.close()
    return hi - lo


def produce(args, cfg):
    ev, t0, b0, b1 = build_stream(cfg)
    if args.warmup:                       # short throwaway replay to warm up the TaskManagers
        ev = ev[ev.event_time < t0 + pd.Timedelta(minutes=15)].reset_index(drop=True)
    admin = AdminClient({"bootstrap.servers": args.bootstrap})
    if args.reset:
        reset_topic(admin, args.topic)
    elif args.topic not in admin.list_topics(timeout=10).topics:
        reset_topic(admin, args.topic)
    elif topic_size(args.bootstrap, args.topic) > 0:
        sys.exit(f"topic '{args.topic}' is not empty; pass --reset to recreate it")

    p = Producer({"bootstrap.servers": args.bootstrap, "linger.ms": 5})
    cols = ["event_time", "key", "value", "priority", "arrival_delay_s", "synthetic"]
    rows = list(ev[cols].itertuples(index=False, name=None))
    wall0 = time.time()
    print(f"sending {len(rows)} events, {len(rows) - int(ev.synthetic.sum())} real + "
          f"{int(ev.synthetic.sum())} burst, accel={args.accel}x, "
          f"expected wall time {(rows[-1][0] - t0).total_seconds() / args.accel:.0f}s")
    for i, (et, key, val, pri, dly, syn) in enumerate(rows):
        due = wall0 + (et - t0).total_seconds() / args.accel
        lag = due - time.time()
        if lag > 0:
            p.poll(0)
            time.sleep(lag)
        msg = dict(seq=i, event_time=to_ms(et), key=str(key), value=float(val),
                   priority=int(pri), arrival_delay_s=int(dly), synthetic=bool(syn),
                   produce_wall_ms=int(time.time() * 1000))
        p.produce(args.topic, key=str(key), value=json.dumps(msg))
        if i % 500 == 0:
            p.poll(0)
    if args.warmup:
        p.flush()
        print("warmup replay done")
        return
    # End-of-stream marker: its event time is 2 min past the slice, so the watermark
    # passes the last real window and Flink emits it. Jobs drop it after watermarking.
    t_end = t0 + pd.Timedelta(hours=cfg["hours"]) + pd.Timedelta(minutes=2)
    p.produce(args.topic, key="__EOS__", value=json.dumps(
        dict(eos=True, event_time=to_ms(t_end), produce_wall_ms=int(time.time() * 1000))))
    p.flush()
    meta = dict(t0_ms=to_ms(t0), burst_start_ms=to_ms(b0), burst_end_ms=to_ms(b1),
                accel=args.accel, n_events=len(rows), wall_start_ms=int(wall0 * 1000))
    pathlib.Path("results").mkdir(exist_ok=True)
    meta_path = "results/flink_run_meta.json" if args.profile == "default" else f"results/flink_run_meta_{args.profile}.json"
    json.dump(meta, open(meta_path, "w"), indent=1)
    print("done in %.1fs; wrote %s" % (time.time() - wall0, meta_path))


def verify(args, cfg):
    ev, t0, b0, b1 = build_stream(cfg)
    expect_total = len(ev)
    expect_burst = int(((ev.event_time >= b0) & (ev.event_time < b1)).sum())
    expect_syn = int(ev.synthetic.sum())

    c = Consumer({"bootstrap.servers": args.bootstrap, "group.id": f"verify-{time.time_ns()}",
                  "auto.offset.reset": "earliest", "enable.auto.commit": False})
    c.assign([TopicPartition(args.topic, 0, 0)])
    got = []
    idle = 0
    while len(got) < expect_total + 1 and idle < 10:
        m = c.poll(1.0)
        if m is None:
            idle += 1
            continue
        if m.error():
            continue
        idle = 0
        got.append(json.loads(m.value()))
    c.close()
    n_eos = sum(1 for g in got if g.get("eos"))
    df = pd.DataFrame([g for g in got if not g.get("eos")])
    b0m, b1m = to_ms(b0), to_ms(b1)
    got_burst = int(((df.event_time >= b0m) & (df.event_time < b1m)).sum())
    got_syn = int(df.synthetic.sum())
    lat = (df.produce_wall_ms.diff().dropna())
    print(f"{'':28}{'inject_burst':>14}{'kafka topic':>14}")
    print(f"{'total events':28}{expect_total:>14}{len(df):>14}")
    print(f"{'events in burst window':28}{expect_burst:>14}{got_burst:>14}")
    print(f"{'synthetic (burst) events':28}{expect_syn:>14}{got_syn:>14}")
    print(f"end-of-stream markers: {n_eos} (expected 1)")
    print(f"burst window (event time): {b0} .. {b1}")
    span_wall = (df.produce_wall_ms.max() - df.produce_wall_ms.min()) / 1000
    span_ev = (df.event_time.max() - df.event_time.min()) / 1000
    print(f"event span {span_ev:.0f}s sent over {span_wall:.0f}s wall -> measured accel {span_ev / span_wall:.1f}x")
    ok = (len(df), got_burst, got_syn, n_eos) == (expect_total, expect_burst, expect_syn, 1)
    print("MATCH" if ok else "MISMATCH")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--bootstrap", default="localhost:9092")
    ap.add_argument("--topic", default="events")
    ap.add_argument("--accel", type=float, default=60.0, help="replay speed-up vs event time")
    ap.add_argument("--reset", action="store_true", help="delete and recreate the topic")
    ap.add_argument("--verify", action="store_true", help="consume back and compare with inject_burst")
    ap.add_argument("--warmup", action="store_true", help="replay only 15 event-minutes; no EOS, no meta")
    ap.add_argument("--shape", default=CFG["burst_shape"])
    ap.add_argument("--mult", type=float, default=CFG["burst_mult"])
    ap.add_argument("--seed", type=int, default=CFG["seed"])
    ap.add_argument("--profile", default="default", help="default | short (see profiles.py)")
    args = ap.parse_args()
    cfg = {**CFG, "burst_shape": args.shape, "burst_mult": args.mult, "seed": args.seed, **PROFILES[args.profile]}
    (verify if args.verify else produce)(args, cfg)
