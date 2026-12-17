# Accuracy debt after load shedding in windowed stream processing

When a stream system is overloaded it sheds events. Its latency recovers within seconds,
but the windowed results it reports stay wrong for much longer, because the shed events
are missing from every sliding window that still covers them. This project measures that
gap: **T_perf**, how long until latency is back under the SLA, against **T_acc**, how long
until the windowed result is back within tolerance of the truth. A latency alert clears
long before the results are right again.

## The accuracy-debt derivation, in three lines

1. A sliding window of length W counts an event from the moment it arrives until it ages
   out W later, so an event shed at time t is missing from every window ending in [t, t+W).
2. Latency recovers as soon as the queue drains (seconds to tens of seconds), but the
   result stays wrong until the shed events have aged out, so T_acc is about W (a little
   less: the error dilutes under tolerance up to one slide early) however fast the system
   catches up.
3. Hence T_acc / T_perf is about W / T_perf, roughly 600 s / 30 s = 20 for a 10-minute
   window: the latency alert clears about one window length before the results are correct.

This follows from sliding-window semantics; it is derivable, not an empirical discovery
(see `docs/limitations.md`). What the experiments add is the metric, the cost of repairing
the debt, and the monitoring blind spot.

## Repository layout

```
src/generators/   make_nyc_stream.py, make_blr_stream.py   raw data -> data/processed/*.parquet
src/analysis/     simulate.py (the simulator), metrics.py (T_acc, T_perf, error, area),
                  grid.py (sweeps A/B/C), compare_recovery.py, run_blr.py, final_results.py
                  (tables and figures), plus small check scripts that back individual
                  claims: normalisation_check.py, spike_check.py, window_shortfall.py,
                  old_config_check.py
src/flink/        the Kafka + Flink pipeline: producer.py, job_truth.py, job_test.py,
                  common.py, collect.py, run_experiment.py, estimator_diagnostic.py,
                  recovery.py (replay by offset; written, not yet wired into job_test.py)
docker/flink/     Dockerfile: Flink 1.18.1 + PyFlink + Kafka connector
docker-compose.yml  Kafka (KRaft) + Flink JobManager + 2 TaskManagers
data/raw/         input datasets (not in git)       data/processed/  generated event streams (not in git)
results/          every CSV the report's numbers come from
figures/          figures        docs/   results.md, limitations.md, phase1_reproduction.md, b2_notes.md
CLAUDE.md         project decisions and the Phase I status block
```

## Dependencies

- Python 3.12 on the host; `pip install -r requirements.txt` (pinned: confluent-kafka,
  pandas, pyarrow, numpy, matplotlib, tabulate).
- Docker with Compose v2 for Phase II (Kafka 3.7.0, Flink 1.18.1; images are pinned).
- Data, placed by hand: `data/raw/yellow_tripdata_2024-01.parquet` (NYC TLC, January
  2024) and `data/raw/Banglore_traffic_Dataset.csv` (Kaggle Bengaluru traffic).

## Two environment constraints

- **PyFlink does not run on the host Python 3.12.** `apache-flink` 1.18.1 supports
  Python 3.8 to 3.11, so the Flink jobs run inside the containers (Python 3.10) and are
  submitted with `docker exec jobmanager flink run -py ...`. Only the producer, the
  collector and the analysis run on the host. `apache-flink` is therefore pinned in the
  Dockerfile and deliberately absent from `requirements.txt`.
- **`pemja`, a PyFlink dependency, has no arm64 wheel.** On Apple silicon pip compiles it
  from source against JDK headers, which the stock Flink image (JRE only) does not have.
  The Dockerfile installs `openjdk-11-jdk-headless` and `build-essential` and links the
  headers into `$JAVA_HOME` before installing PyFlink. The first `docker compose build`
  takes several minutes.

## How the scripts find each other (read this before running anything)

Everything is run **from the project root** as `python src/<folder>/<script>.py`. Two
reasons it matters:

- `src/analysis/` scripts import each other by bare name (`from simulate import run`,
  `from metrics import t_acc`). Python puts the script's own folder on `sys.path`, so this
  works only when the script is launched by path; `import simulate` from a notebook or from
  another folder fails.
- Data paths (`data/processed/nyc_events.parquet`, `results/...`) are relative to the
  project root. Running `grid.py` from inside `src/analysis/` fails with `No such file or
  directory: 'data/processed/nyc_events.parquet'`.

Code outside `src/analysis/` that needs the simulator adds the folder itself, at the top of
the file, which works regardless of the working directory:

```python
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "analysis"))
from simulate import inject_burst, burst_profile
```

## Reproducing the results, in order

Phase I, the simulator (no Docker needed):

```bash
pip install -r requirements.txt
python src/generators/make_nyc_stream.py        # -> data/processed/nyc_events.parquet (2.87M events)
python src/generators/make_blr_stream.py        # -> data/processed/blr_events.parquet (1.67M events)
python src/analysis/metrics.py                  # self-test: prints T_acc 600, T_perf 30, ratio 20
python src/analysis/simulate.py                 # one run per shedding strategy -> figures/sim_shedding.png
python src/analysis/compare_recovery.py         # -> figures/sim_recovery.png
python src/analysis/grid.py                     # 3 sweeps x 5 seeds -> results/grid_{A,B,C}.csv
python src/analysis/run_blr.py                  # -> figures/blr_shedding.png
```

Checks behind individual claims (each writes a CSV to `results/`):

```bash
python src/analysis/normalisation_check.py      # burst-load normalisation, with and without
python src/analysis/spike_check.py              # spike: T_perf versus latency during the burst
python src/analysis/window_shortfall.py         # why T_acc falls slightly short of W
python src/analysis/old_config_check.py         # the original capacity-2.16/s repair-cost numbers
```

Tables and figures for the report (skips sections whose input files are missing):

```bash
python src/analysis/final_results.py            # T1, T2, T5, T6, F3, F5; or name them: ... T1 F5
```

Phase II, the Kafka + Flink pipeline:

```bash
docker compose build && docker compose up -d    # Flink UI at http://localhost:8081 shows 2 task managers
python src/flink/producer.py --reset --accel 60 # replay 2 h of NYC events + the burst into topic `events`
python src/flink/producer.py --verify           # counts must match simulate.inject_burst (seed 42)
docker exec jobmanager flink run -py /opt/jobs/job_truth.py -pyfs /opt/jobs/common.py --bounded
python src/flink/collect.py --topic flink_truth --out results/flink_truth.csv   # ground truth
for s in backpressure random reweight ratelimit value; do
  python src/flink/run_experiment.py --strategy $s   # -> results/flink_{test,events,latency}_$s.csv
done
python src/flink/estimator_diagnostic.py        # offline operator logic vs the simulator, 5 seeds
```

`run_experiment.py` restarts the TaskManagers, runs a throwaway warmup job, submits the
test job, replays the events, cancels the job and collects the CSVs. Each run takes about
three and a half minutes. Run order is recorded in `results/flink_run_log.csv`.

## Interactive demo

`demo/accuracy_debt_demo.html` is one self-contained file (no build, no network, no CDN, no `fetch()`): open it
in a browser, from `file://` if you like. Nine controls, two stacked charts on one time axis (p95 latency against
the SLA, relative error against tau), the accuracy-debt gap shaded across both, and readouts for T_perf, T_acc,
ratio, peak error, events dropped and repair cost. Presets: "The spike blind spot", "Repair vs rebuild",
"Window length law"; "Replay our measured run" overlays `results/flink_error_random.csv` (inlined). Deep links for a
live review: `#preset=spike`, `#preset=repair`, `#preset=window`, `#measured`.

The simulation is a JavaScript port of `src/analysis/simulate.py` + `metrics.py` with the same parameter names,
on the same 2-hour NYC slice (inlined). It also ports numpy's `default_rng` (SeedSequence, PCG64, `choice`,
`integers`), pandas' legacy MT19937 `sample`, and numpy's unstable `argsort` and pandas' `value_counts` tie order, so the
same seed gives the same events. Its latency is the simulator's backlog model, so its T_perf is a lower bound and
its ratio an upper bound (see `docs/results.md`, T6S).

```
python demo/make_demo.py                  # assemble the HTML from demo/src/ (authoring only; the HTML needs no build)
python -m pytest tests/test_js_parity.py  # needs node; or: python tests/test_js_parity.py
```

`tests/test_js_parity.py` extracts the script blocks from the built HTML, runs them in node, and asserts that
T_acc, T_perf and the dropped-event count are **identical** to `simulate.run()` on six configurations (every shedding
and recovery strategy and burst shape, different windows, headroom, tau, SLA and seeds), plus peak error to 1e-9,
the numpy-generator building blocks, that the inlined data is the grid slice, and that the HTML is not stale
relative to `demo/src/`. Never loosen it; if it fails, fix the JS. While building it, the test found three real
port bugs (replay time earlier than event time, numpy's 32-bit buffer after Lemire rejection, and
`SMALL_QUICKSORT = 15`), all fixed in the JS.

## Status

- **Phase I (simulator): complete.** See `docs/results.md` and `docs/phase1_reproduction.md`
  (the re-run against the numbers in `CLAUDE.md`).
- **Phase II (Flink): partly complete.** The cluster, producer, ground-truth job, and test job
  with token-bucket shedding and the five strategies are built and verified (the ground-truth
  window counts match the simulator exactly). **The four recovery strategies in the Flink job
  and the measured T_acc / T_perf comparison against the simulator are not built.** T_perf in
  the simulator is therefore still model-based; see `docs/limitations.md`.
- Housekeeping left: `validate_blr.py` reads the older `data/synthetic/blr_events.parquet`, while
  `make_blr_stream.py` now writes straight to `data/processed/`; `map_blr_schema.py` is a leftover
  from that earlier route.
