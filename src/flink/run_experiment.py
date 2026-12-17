"""Run one test-job experiment end to end from the host.

    python src/flink/run_experiment.py --strategy random [--recovery resume] [--accel 60]

reset topics -> submit job (detached) -> replay events -> let output settle ->
cancel the job it started -> collect CSVs into results/.
"""
import sys, pathlib
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[0] / "analysis"))
sys.path.insert(0, str(HERE))

import argparse, datetime, json, os, re, subprocess, time, urllib.request
import pandas as pd
from confluent_kafka.admin import AdminClient
from simulate import CFG, load_slice
from producer import reset_topic
from profiles import PROFILES
from collect import collect

REST = "http://localhost:8081"


def capacity(cfg):
    """Same definition as simulate.run(): capacity_mult x pre-burst arrival rate."""
    ev, t0, _ = load_slice(cfg["dataset"], cfg["hours"], cfg["start"])
    b0 = t0 + pd.Timedelta(minutes=cfg["burst_at_min"])
    return cfg["capacity_mult"] * len(ev[ev.event_time < b0]) / (b0 - t0).total_seconds()


def job_state(jid):
    return json.load(urllib.request.urlopen(f"{REST}/jobs/{jid}"))["state"]


def fresh_taskmanagers(n=2):
    """Each job starts Python workers that leak direct memory in the TaskManager; after
    several jobs it OOMs. Restart them between runs so every run starts clean."""
    subprocess.run(["docker", "compose", "restart", "taskmanager"], capture_output=True, check=True)
    for _ in range(90):
        try:
            if len(json.load(urllib.request.urlopen(f"{REST}/taskmanagers"))["taskmanagers"]) >= n:
                return
        except Exception:
            pass
        time.sleep(1)
    sys.exit("task managers did not come back")


def submit(args_list, env=()):
    r = subprocess.run(["docker", "exec", *sum((["-e", e] for e in env), []), "jobmanager", "flink", "run", "-d", "-py",
                        "/opt/jobs/job_test.py", "-pyfs", "/opt/jobs/common.py"] + args_list,
                       capture_output=True, text=True)
    m = re.search(r"JobID (\w{32})", r.stdout + r.stderr)
    if not m:
        sys.exit("submit failed:\n" + r.stdout[-1500:] + r.stderr[-1500:])
    jid = m.group(1)
    for _ in range(60):
        if job_state(jid) == "RUNNING":
            break
        time.sleep(1)
    time.sleep(5)                           # let the Kafka source attach
    return jid


def cancel(jid):
    subprocess.run(["docker", "exec", "jobmanager", "flink", "cancel", jid], capture_output=True)


def warmup(admin, cap, accel, bucket_s):
    """Throwaway job after a TaskManager restart: same operator chain, separate topics,
    output discarded. Warms the JVM (JIT) so the measured run is not inflated by it."""
    for t in ("warm", "warm_out", "warm_out_ev"):
        if t in admin.list_topics(timeout=10).topics:
            for f in admin.delete_topics([t]).values():
                f.result()
    time.sleep(2)
    reset_topic(admin, "warm")
    jid = submit(["--topic", "warm", "--strategy", "ratelimit", "--out", "warm_out",
                  "--cap", f"{cap:.6f}", "--accel", str(accel), "--bucket-s", str(bucket_s)])
    try:
        subprocess.run([sys.executable, str(HERE / "producer.py"), "--topic", "warm",
                        "--warmup", "--accel", str(accel)], check=True,
                       stdout=subprocess.DEVNULL)
        time.sleep(5)
    finally:
        cancel(jid)


def next_run_order():
    path = "results/flink_run_log.csv"
    return 1 + (int(pd.read_csv(path).run_order.max()) if os.path.exists(path) else 0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--strategy", required=True)
    ap.add_argument("--recovery", default="resume")
    ap.add_argument("--accel", type=float, default=60.0)
    ap.add_argument("--profile", default="default", help="default | short (1x, see profiles.py)")
    ap.add_argument("--settle", type=int, default=12, help="seconds to wait after the replay ends")
    a = ap.parse_args()
    cfg = {**CFG, "shedding": a.strategy, "recovery": a.recovery, **PROFILES[a.profile]}
    tag = a.strategy if a.recovery == "resume" else f"{a.strategy}_{a.recovery}"
    if a.profile != "default":
        tag += "_" + a.profile
    env = [f"SPALAB_WINDOW_S={int(cfg['window_min'] * 60)}", f"SPALAB_SLIDE_S={int(cfg['slide_min'] * 60)}"]
    out = f"flink_test_{tag}"
    cap = capacity(cfg)
    fresh_taskmanagers()
    order, started = next_run_order(), datetime.datetime.utcnow().isoformat(timespec="seconds")

    admin = AdminClient({"bootstrap.servers": "localhost:9092"})
    warmup(admin, cap, 60.0, cfg["bucket_s"])   # JIT warm-up is always at 60x (short)
    reset_topic(admin, "events")
    for t in (out, out + "_ev"):        # fresh, explicitly created: a job that starts while a
        reset_topic(admin, t)           # topic is still being deleted loses its first windows

    args_list = ["--strategy", a.strategy, "--out", out, "--cap", f"{cap:.6f}",
                 "--accel", str(a.accel), "--bucket-s", str(cfg["bucket_s"]), "--seed", str(cfg["seed"])]
    if a.recovery != "resume":
        args_list += ["--recovery", a.recovery]
    jid = submit(args_list, env)
    try:
        print(f"run {order}: job {jid} running; cap={cap:.3f}/s -> replaying at {a.accel}x")
        subprocess.run([sys.executable, str(HERE / "producer.py"), "--accel", str(a.accel),
                        "--profile", a.profile], check=True)
        time.sleep(a.settle)
        print("job state after replay:", job_state(jid))
    finally:
        cancel(jid)
    w = collect(out, f"results/flink_test_{tag}.csv", "windows")
    e = collect(out + "_ev", f"results/flink_events_{tag}.csv", "events")
    lat = w[["window_end", "key", "max_produce_wall_ms", "emit_wall_ms"]].copy()
    lat["latency_ms"] = lat.emit_wall_ms - lat.max_produce_wall_ms
    for name, df in (("test", w), ("events", e), ("latency", lat)):
        df["run_order"], df["run_started_utc"] = order, started      # for order-effect checks
        df.to_csv(f"results/flink_{name}_{tag}.csv", index=False)
    row = dict(run_order=order, run_started_utc=started, strategy=a.strategy, recovery=a.recovery,
               accel=a.accel, profile=a.profile, job_id=jid, warmup_job=True, taskmanagers_restarted=True,
               events=len(e), dropped=int((e.admitted == 0).sum()))
    log = "results/flink_run_log.csv"
    pd.concat([pd.read_csv(log) if os.path.exists(log) else pd.DataFrame(), pd.DataFrame([row])]
              ).to_csv(log, index=False)
    print(f"events: {len(e)}  dropped: {int((e.admitted == 0).sum())}")


if __name__ == "__main__":
    main()
