"""Run one test-job experiment end to end from the host.

    python src/flink/run_experiment.py --strategy random [--recovery resume] [--accel 60]

reset topics -> submit job (detached) -> replay events -> let output settle ->
cancel the job it started -> collect CSVs into results/.
"""
import sys, pathlib
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[0] / "analysis"))
sys.path.insert(0, str(HERE))

import argparse, json, re, subprocess, time, urllib.request
import pandas as pd
from confluent_kafka.admin import AdminClient
from simulate import CFG, load_slice
from producer import reset_topic
from collect import collect

REST = "http://localhost:8081"


def capacity(cfg):
    """Same definition as simulate.run(): capacity_mult x pre-burst arrival rate."""
    ev, t0, _ = load_slice(cfg["dataset"], cfg["hours"], cfg["start"])
    b0 = t0 + pd.Timedelta(minutes=cfg["burst_at_min"])
    return cfg["capacity_mult"] * len(ev[ev.event_time < b0]) / (b0 - t0).total_seconds()


def job_state(jid):
    return json.load(urllib.request.urlopen(f"{REST}/jobs/{jid}"))["state"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--strategy", required=True)
    ap.add_argument("--recovery", default="resume")
    ap.add_argument("--accel", type=float, default=60.0)
    ap.add_argument("--settle", type=int, default=12, help="seconds to wait after the replay ends")
    a = ap.parse_args()
    cfg = {**CFG, "shedding": a.strategy, "recovery": a.recovery}
    tag = a.strategy if a.recovery == "resume" else f"{a.strategy}_{a.recovery}"
    out = f"flink_test_{tag}"
    cap = capacity(cfg)

    admin = AdminClient({"bootstrap.servers": "localhost:9092"})
    reset_topic(admin, "events")
    for t in (out, out + "_ev"):
        if t in admin.list_topics(timeout=10).topics:
            for f in admin.delete_topics([t]).values():
                f.result()
    time.sleep(2)

    cmd = ["docker", "exec", "jobmanager", "flink", "run", "-d", "-py", "/opt/jobs/job_test.py",
           "-pyfs", "/opt/jobs/common.py", "--strategy", a.strategy, "--out", out,
           "--cap", f"{cap:.6f}", "--accel", str(a.accel), "--bucket-s", str(cfg["bucket_s"]),
           "--seed", str(cfg["seed"])]
    if a.recovery != "resume":
        cmd += ["--recovery", a.recovery]
    r = subprocess.run(cmd, capture_output=True, text=True)
    m = re.search(r"JobID (\w{32})", r.stdout + r.stderr)
    if not m:
        sys.exit("submit failed:\n" + r.stdout[-1500:] + r.stderr[-1500:])
    jid = m.group(1)
    try:
        for _ in range(60):
            if job_state(jid) == "RUNNING":
                break
            time.sleep(1)
        time.sleep(5)                       # let the Kafka source attach
        print(f"job {jid} running; cap={cap:.3f}/s -> replaying at {a.accel}x")
        subprocess.run([sys.executable, str(HERE / "producer.py"), "--accel", str(a.accel)],
                       check=True)
        time.sleep(a.settle)
        print("job state after replay:", job_state(jid))
    finally:
        subprocess.run(["docker", "exec", "jobmanager", "flink", "cancel", jid],
                       capture_output=True)
    w = collect(out, f"results/flink_test_{tag}.csv", "windows")
    e = collect(out + "_ev", f"results/flink_events_{tag}.csv", "events")
    lat = w[["window_end", "key", "max_produce_wall_ms", "emit_wall_ms"]].copy()
    lat["latency_ms"] = lat.emit_wall_ms - lat.max_produce_wall_ms
    lat.to_csv(f"results/flink_latency_{tag}.csv", index=False)
    print(f"events: {len(e)}  dropped: {int((e.admitted == 0).sum())}")


if __name__ == "__main__":
    main()
