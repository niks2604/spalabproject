"""Offline diagnostic: simulator vs the streaming operator's shedding logic, 5 seeds.
Runs the same Shed class as job_test.py with PyFlink stubbed out (no cluster).
Run from the project root:  python src/flink/estimator_diagnostic.py   -> results/estimator_diagnostic.json"""
import sys, types, argparse, json
sys.path.insert(0,"src/analysis"); sys.path.insert(0,"src/flink")
for m in ["pyflink","pyflink.common","pyflink.datastream","pyflink.datastream.functions","common"]:
    sys.modules[m]=types.ModuleType(m)
sys.modules["pyflink.common"].Types=types.SimpleNamespace(STRING=lambda:None)
sys.modules["pyflink.common"].WatermarkStrategy=None
sys.modules["pyflink.datastream"].OutputTag=lambda *a:"EV"
sys.modules["pyflink.datastream.functions"].ProcessFunction=object
c=sys.modules["common"]
for n in ["kafka_source","kafka_sink","parse","assign_event_time","windowed_counts","fast_bundles_env"]: setattr(c,n,None)
import job_test, producer, numpy as np, pandas as pd
from simulate import CFG, run, token_bucket
import grid
SEEDS = grid.SEEDS

def shed_drops(strategy, seed, oracle=False, det_spend=False):
    cfg = {**CFG, "seed": seed}
    ev, t0, b0, b1 = producer.build_stream(cfg)          # stream rebuilt per seed, as in the simulator
    cap = 3*len(ev[(ev.event_time < b0) & (~ev.synthetic)])/1800
    ems = [producer.to_ms(t) for t in ev.event_time]
    n_true = pd.Series(np.array(ems)//1000).value_counts().to_dict()
    a = argparse.Namespace(strategy=strategy, cap=cap, accel=1e9, bucket_s=5.0, seed=seed)
    sh = job_test.Shed(a); sh.open(None)
    orig = sh._roll; st = {"allow": 0, "sec": None}
    def roll(s):
        if s == sh.cur: return
        if det_spend and sh.cur is not None:
            sh.used = min(n_true[sh.cur], st["allow"])    # simulator spends a = min(n, floor(bucket))
        orig(s)
        st["allow"] = sh.allow
        if oracle: sh.prev_n = n_true[s]
    sh._roll = roll
    kept = 0
    for i, r in enumerate(ev.itertuples()):
        d = dict(seq=i, event_time=ems[i], key=str(r.key), priority=int(r.priority), produce_wall_ms=0)
        kept += any(isinstance(o, dict) for o in sh.process_element(d, None))
    return len(ev) - kept

out = {"seeds": SEEDS}
out["sim_random"] = [run({**CFG, "shedding": "random", "seed": s})["dropped"] for s in SEEDS]
out["sim_ratelimit"] = [run({**CFG, "shedding": "ratelimit", "seed": s})["dropped"] for s in SEEDS]
out["op_random"] = [shed_drops("random", s) for s in SEEDS]
out["oracle_random"] = [shed_drops("random", s, oracle=True) for s in SEEDS]
out["oracle_detspend_random"] = [shed_drops("random", s, oracle=True, det_spend=True) for s in SEEDS]
out["op_ratelimit"] = [shed_drops("ratelimit", s) for s in SEEDS]
out["op_value"] = [shed_drops("value", s) for s in SEEDS]
out["sim_value"] = [run({**CFG, "shedding": "value", "seed": s})["dropped"] for s in SEEDS]
json.dump(out, open("results/estimator_diagnostic.json", "w"), indent=1)
for k, v in out.items():
    if k != "seeds": print(f"{k:24} {v}  mean {np.mean(v):6.1f} +/- {np.std(v, ddof=1):4.1f}")
