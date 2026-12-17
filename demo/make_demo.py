"""Assemble demo/accuracy_debt_demo.html (one self-contained file) from demo/src/*.

    python demo/make_demo.py            # from the project root

Inlines: the 2-hour NYC slice used by the grid (t, key, priority), the measured Flink error curve
(results/flink_error_random.csv), numpy-compatible RNGs, the simulator port and the UI. The output
needs no build, network or fetch(); open it from a file:// URL.
"""
import json, pathlib, sys
ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src" / "analysis"))
import pandas as pd
from simulate import CFG, load_slice

ev, t0, _ = load_slice(str(ROOT / CFG["dataset"]), 2, CFG["start"])
keys = sorted(ev.key.unique(), key=str)
kid = {k: i for i, k in enumerate(keys)}
data = dict(t=((ev.event_time - t0).dt.total_seconds()).astype(int).tolist(),
            key=[kid[k] for k in ev.key], pri=ev.priority.astype(int).tolist(), nkeys=len(keys))
m = pd.read_csv(ROOT / "results" / "flink_error_random.csv", parse_dates=["window_end"])
measured = [[int((w - t0).total_seconds()), round(float(e), 6)] for w, e in zip(m.window_end, m.relative_error)]
src = ROOT / "demo" / "src"
html = (src / "template.html").read_text()
html = html.replace("/*DATA*/", "const DATA=" + json.dumps(data, separators=(",", ":")) + ";\nconst MEASURED=" + json.dumps(measured, separators=(",", ":")) + ";")
html = html.replace("/*SIMCORE*/", (src / "rng.js").read_text() + "\n" + (src / "sim_core.js").read_text())
html = html.replace("/*UI*/", (src / "ui.js").read_text())
out = ROOT / "demo" / "accuracy_debt_demo.html"
out.write_text(html)
print(f"wrote {out} ({out.stat().st_size / 1024:.0f} KB; {len(data['t'])} events, {len(measured)} measured windows)")
