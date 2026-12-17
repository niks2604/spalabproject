"""Test job: the same window as job_truth, behind a shedding operator that has a
finite service rate (capacity). Shedding + queueing happen inside Flink.

    flink run -py /opt/jobs/job_test.py -pyfs /opt/jobs/common.py --strategy random ...

Output topics:  <out>          per-window rows   (window_end, key, count, weighted, ...)
                <out>_ev       per-event rows    (seq, event_time, key, admitted, weight, lat_ms)
"""
import argparse, random, time

from pyflink.common import Types, WatermarkStrategy
from pyflink.datastream import OutputTag
from pyflink.datastream.functions import ProcessFunction
from common import (kafka_source, kafka_sink, parse, assign_event_time, windowed_counts,
                    fast_bundles_env)

STRATEGIES = ["backpressure", "random", "reweight", "ratelimit", "value"]
EV_TAG = OutputTag("ev", Types.STRING())


class Shed(ProcessFunction):
    """Token-bucket admission + a single-server queue.

    The bucket is driven by EVENT time (refilled once per event second, depth =
    cap * bucket_s), exactly as the simulator's token_bucket(). `allow` is the
    whole tokens available at the start of the second. A stream cannot see how many
    events the current second will bring, so random/reweight/value use the previous
    second's arrivals as the estimate (the simulator knows the true count).
    """

    def __init__(self, a):
        self.a = a

    def open(self, ctx):
        a = self.a
        self.rng = random.Random(a.seed)
        self.depth = a.cap * a.bucket_s
        self.bucket = self.depth
        self.cur = None
        self.allow = self.used = self.n = self.high = 0
        self.prev_n = self.prev_high = 0
        self.svc = 1.0 / (a.cap * a.accel)      # wall seconds to serve one event
        self.free_at = 0.0
        self.dropped = []                       # offsets (seq) of dropped events

    def _roll(self, sec):
        if sec == self.cur:                     # same event second: counters keep running
            return
        gap = 1 if self.cur is None else sec - self.cur
        if self.cur is not None:
            self.bucket = max(0.0, self.bucket - self.used)
            self.prev_n, self.prev_high = (self.n, self.high) if gap == 1 else (0, 0)
        for _ in range(min(gap, int(self.a.bucket_s) + 2)):
            self.bucket = min(self.depth, self.bucket + self.a.cap)
        self.cur, self.allow = sec, int(self.bucket)
        self.used = self.n = self.high = 0

    def process_element(self, e, ctx):
        if e.get("eos"):
            yield e
            return
        a = self.a
        self._roll(e["event_time"] // 1000)
        self.n += 1
        hi = e["priority"] >= 1
        self.high += hi

        keep, w = True, 1.0
        s = a.strategy
        if s == "ratelimit":
            keep = self.used < self.allow
        elif s in ("random", "reweight"):
            kr = min(1.0, self.allow / max(self.prev_n, 1))
            keep = self.rng.random() < kr
            if s == "reweight" and keep:
                w = 1.0 / kr
        elif s == "value":
            reserve = min(self.allow, self.prev_high)
            keep = self.used < (self.allow if hi else self.allow - reserve)

        lat = -1
        if keep:
            self.used += 1
            now = time.time()                    # single-server queue: block until served
            self.free_at = max(now, self.free_at) + self.svc
            if self.free_at > now:
                time.sleep(self.free_at - now)
            lat = int(time.time() * 1000) - e["produce_wall_ms"]
            e["w"] = w
            yield e
        else:
            self.dropped.append(e["seq"])
        yield EV_TAG, f"{e['seq']},{e['event_time']},{e['key']},{int(keep)},{w:.4f},{lat}"


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--topic", default="events")
    ap.add_argument("--out", required=True)
    ap.add_argument("--strategy", choices=STRATEGIES, required=True)
    ap.add_argument("--cap", type=float, required=True, help="capacity, events per EVENT second")
    ap.add_argument("--accel", type=float, default=60.0)
    ap.add_argument("--bucket-s", type=float, default=5.0)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    env = fast_bundles_env()
    env.set_parallelism(1)
    raw = env.from_source(kafka_source(args.topic, False, "test"),
                          WatermarkStrategy.no_watermarks(), "events")
    shed = parse(raw).process(Shed(args))
    shed.get_side_output(EV_TAG).sink_to(kafka_sink(args.out + "_ev"))
    windowed_counts(assign_event_time(shed)).sink_to(kafka_sink(args.out))
    env.execute(f"test-{args.strategy}")
