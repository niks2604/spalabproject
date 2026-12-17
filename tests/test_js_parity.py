"""Parity test: the JavaScript simulator inside demo/accuracy_debt_demo.html against src/analysis/simulate.py.

Runs the Python simulator and the JS port (via node, on the script blocks extracted from the built HTML,
i.e. the code the browser actually runs) on the same configurations and seeds, and asserts that
T_acc, T_perf and the number of dropped events are IDENTICAL. Peak error, window-event count and
replayed-event count are also compared (peak error to 1e-9). Never loosen this test: if it fails, fix the JS.

    python -m pytest tests/test_js_parity.py -q      (or: python tests/test_js_parity.py)
"""
import json, math, pathlib, re, subprocess, sys, tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src" / "analysis"))
import numpy as np
from simulate import CFG, load_slice, run

HTML = ROOT / "demo" / "accuracy_debt_demo.html"

# six configurations: every shedding and recovery strategy and burst shape appears at least once,
# with different windows, magnitudes, durations, headroom, tau, SLA and seeds.
CONFIGS = [
    dict(shedding="random", recovery="resume"),                                                   # the default
    dict(shedding="reweight", recovery="resume", seed=43),
    dict(shedding="ratelimit", recovery="hold", burst_shape="ramp", burst_mult=8.0, seed=45),
    dict(shedding="value", recovery="repair", burst_shape="sawtooth", window_min=15, capacity_mult=2.0, seed=44),
    dict(shedding="backpressure", recovery="resume", window_min=5, burst_len_min=1.0, tau=0.1, sla_s=3.0),
    dict(shedding="random", recovery="rebuild", burst_shape="spike", burst_mult=4.0, capacity_mult=1.5, tau=0.01, seed=46),
]


def block(html, ident):
    m = re.search(r'<script id="%s">(.*?)</script>' % ident, html, re.S)
    assert m, f"script block {ident} not found in {HTML}"
    return m.group(1)


def run_js(configs):
    html = HTML.read_text()
    runner = block(html, "data") + "\n" + block(html, "sim-core") + """
;const cfgs = JSON.parse(require('fs').readFileSync(process.argv[2], 'utf8'));
const out = cfgs.map(c => { const r = simulate(c, DATA);
  return { T_acc: r.T_acc, T_perf: r.T_perf, dropped: r.dropped, peak_err: r.peak_err,
           window_events: r.window_events, replayed: r.replayed, n: r.n, cap_s: r.cap_s }; });
console.log(JSON.stringify(out));
"""
    with tempfile.TemporaryDirectory() as d:
        (pathlib.Path(d) / "run.js").write_text(runner)
        (pathlib.Path(d) / "cfgs.json").write_text(json.dumps(configs))
        p = subprocess.run(["node", str(pathlib.Path(d) / "run.js"), str(pathlib.Path(d) / "cfgs.json")],
                           capture_output=True, text=True, timeout=300)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout)


def nz(x):          # Python NaN <-> JS null
    return None if (x is None or (isinstance(x, float) and math.isnan(x))) else float(x)


def test_html_is_built_from_current_sources():
    html = HTML.read_text()
    src = ROOT / "demo" / "src"
    for ident, files in (("sim-core", ["rng.js", "sim_core.js"]), ("ui", ["ui.js"])):
        assert block(html, ident).strip() == "\n".join(( src / f).read_text() for f in files).strip(), \
            f"{ident} block is stale: run python demo/make_demo.py"


def test_embedded_data_is_the_grid_slice():
    html = HTML.read_text()
    js = block(html, "data")
    data = json.loads(re.search(r"const DATA=(\{.*?\});", js, re.S).group(1))
    ev, t0, _ = load_slice(str(ROOT / CFG["dataset"]), 2, CFG["start"])
    assert data["t"] == ((ev.event_time - t0).dt.total_seconds().astype(int)).tolist()
    assert data["pri"] == ev.priority.astype(int).tolist()
    keys = sorted(ev.key.unique(), key=str)
    assert [keys[i] for i in data["key"]] == ev.key.tolist()


def test_js_generators_match_numpy():
    """The building blocks behind 'same seed': PCG64 draws, Generator.choice(p), Generator.integers (incl. the
    32-bit buffer), RandomState.randint, and numpy's unstable argsort on arrays with many ties."""
    import numpy as np
    html = HTML.read_text()
    runner = block(html, "sim-core") + """
;const out = {};
out.rand = [42, 43, 46].map(s => { const r = new PCG64(s); return Array.from({length: 5}, () => r.random()); });
out.choice = [42, 7].map(s => Array.from(new PCG64(s).choiceP(40, Float64Array.from({length: 200}, (_, i) => (i % 7) + 1))));
out.ints = [1, 2, 3, 4, 5, 46, 100].map(s => { const r = new PCG64(s); r.random(); return [r.integers(1e9), r.integers(1e9), r.integers(1e9), r.random()]; });
out.mt = [5, 188971193].map(s => Array.from(new MT19937(s).randint(59, 30)));
const rs = JSON.parse(require('fs').readFileSync(process.argv[2], 'utf8'));
out.sort = rs.map(a => Array.from(numpyArgsort(Float64Array.from(a))));
console.log(JSON.stringify(out));
"""
    g = np.random.default_rng(1)
    arrays = [np.sort(g.integers(0, max(3, n // 3), n)).tolist() for n in (17, 200, 1000, 8801)] + \
             [g.integers(0, max(3, n // 3), n).tolist() for n in (17, 40, 1000, 8801)]
    with tempfile.TemporaryDirectory() as d:
        (pathlib.Path(d) / "run.js").write_text(runner); (pathlib.Path(d) / "a.json").write_text(json.dumps(arrays))
        p = subprocess.run(["node", str(pathlib.Path(d) / "run.js"), str(pathlib.Path(d) / "a.json")], capture_output=True, text=True, timeout=300)
    assert p.returncode == 0, p.stderr
    js = json.loads(p.stdout)
    assert js["rand"] == [np.random.default_rng(s).random(5).tolist() for s in (42, 43, 46)]
    assert js["choice"] == [np.random.default_rng(s).choice(200, size=40, p=(np.arange(200) % 7 + 1) / sum(np.arange(200) % 7 + 1)).tolist() for s in (42, 7)]
    exp_ints = []
    for s in (1, 2, 3, 4, 5, 46, 100):
        r = np.random.default_rng(s); r.random(); exp_ints.append([int(r.integers(1e9)), int(r.integers(1e9)), int(r.integers(1e9)), float(r.random())])
    assert js["ints"] == exp_ints
    assert js["mt"] == [np.random.RandomState(s).randint(0, 59, 30).tolist() for s in (5, 188971193)]
    assert js["sort"] == [np.argsort(np.array(a), kind="quicksort").tolist() for a in arrays]


def test_js_matches_python():
    js = run_js(CONFIGS)
    for cfg, j in zip(CONFIGS, js):
        full = {**CFG, **cfg}
        r = run(full)
        tag = json.dumps(cfg)
        assert nz(r["T_acc"]) == j["T_acc"], f"T_acc differs for {tag}: py={r['T_acc']} js={j['T_acc']}"
        assert nz(r["T_perf"]) == j["T_perf"], f"T_perf differs for {tag}: py={r['T_perf']} js={j['T_perf']}"
        assert r["dropped"] == j["dropped"], f"dropped differs for {tag}: py={r['dropped']} js={j['dropped']}"
        assert r["n"] == j["n"], f"event count differs for {tag}"
        assert r["window_events"] == j["window_events"], f"window_events differs for {tag}"
        assert abs(r["peak_err"] - j["peak_err"]) < 1e-9, f"peak_err differs for {tag}: {r['peak_err']} vs {j['peak_err']}"
        replayed = {"repair": r["dropped"], "rebuild": r["window_events"]}.get(full["recovery"], 0)
        assert replayed == j["replayed"], f"replayed differs for {tag}"
        print(f"OK {tag}: T_acc={r['T_acc']} T_perf={r['T_perf']} dropped={r['dropped']} peak={r['peak_err']:.4f}")


if __name__ == "__main__":
    test_html_is_built_from_current_sources(); test_embedded_data_is_the_grid_slice(); test_js_generators_match_numpy(); test_js_matches_python()
    print("PARITY: all configurations match")
