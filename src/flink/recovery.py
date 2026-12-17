"""Recovery for dropped events: re-read them from the Kafka log by offset.

The shedding operator keeps only the OFFSETS of events it dropped (a list of ints).
repair / rebuild call replay() once, at their configured lag after the burst; it
seeks to each run of consecutive dropped offsets and reads those events back from
the topic. Nothing but the offsets is held in memory. That is the point of a
replayable log: the dropped data is recoverable without having been buffered.

Strategies (same lags as the simulator's CFG, in EVENT seconds):
    resume   do nothing
    hold     keep admitting only `hold_keep` of arrivals for `hold_s` after the burst
    repair   replay all dropped events at burst_end + repair_s   (60 s)
    rebuild  replay all dropped events at burst_end + rebuild_s  (300 s)
In the simulator a replayed event counts with weight 1 and supersedes reweighting.
"""
import json

RECOVERIES = ["resume", "hold", "repair", "rebuild"]


def runs(offsets):
    """[3,4,5,9,10] -> [(3,5),(9,10)]  (inclusive consecutive runs)."""
    out = []
    for o in sorted(offsets):
        if out and o == out[-1][1] + 1:
            out[-1][1] = o
        else:
            out.append([o, o])
    return [tuple(r) for r in out]


def replay(bootstrap, topic, offsets, partition=0, timeout_s=30):
    """Return the events at `offsets`, re-read from Kafka, as a list of dicts."""
    from confluent_kafka import Consumer, TopicPartition
    if not offsets:
        return []
    c = Consumer({"bootstrap.servers": bootstrap, "group.id": "replay",
                  "enable.auto.commit": False, "auto.offset.reset": "earliest"})
    got = []
    try:
        for lo, hi in runs(offsets):
            c.assign([TopicPartition(topic, partition, lo)])
            need = hi - lo + 1
            idle = 0
            while need > 0 and idle < timeout_s:
                m = c.poll(1.0)
                if m is None or m.error():
                    idle += 1
                    continue
                if m.offset() > hi:
                    break
                got.append(json.loads(m.value()))
                need -= 1
    finally:
        c.close()
    return got
