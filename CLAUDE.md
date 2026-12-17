## Decisions made
- Engine: Kafka + Flink (event-time sliding windows)
- Datasets: NYC Yellow Taxi (Jan 2024, real) + Bengaluru traffic (synthetic events anchored on the Kaggle dataset)
- Error: relative error per key, |yhat - y| / y, volume-weighted over top-K keys
- tau = 5% (sensitivity at 1% and 10%); T_acc = first time error <= tau for M consecutive windows
- SLA: p95 latency <= 2s; T_perf = sustained for 30s
- Fallback: if "add workers" repair is too hard, simulate repair by replaying dropped events from Kafka
- Reduced grid on Bengaluru (2 burst shapes, 2 magnitudes, 1 window length)
## Phase I status: COMPLETE (simulator)

Built and working:
- src/generators/make_nyc_stream.py   -> data/processed/nyc_events.parquet (2.87M events)
- src/generators/make_blr_stream.py   -> data/processed/blr_events.parquet (1.67M events)
- src/analysis/metrics.py             -> window_error, t_acc, t_perf, error_area
- src/analysis/simulate.py            -> full simulator: burst shapes, 5 shedding, 4 recovery
- src/analysis/compare_recovery.py    -> recovery comparison + cost
- src/analysis/grid.py                -> 3 sweeps x 5 seeds, writes results/grid_{A,B,C}.csv
- src/analysis/run_blr.py             -> same on Bengaluru

Common event schema: event_time, key, value, priority, arrival_delay_s

Results (NYC, window=10min, burst=5x step 2min, capacity=3x normal):
- T_acc = window length exactly (5/10/30 min -> 300/600/1752 s); with total burst load held equal across shapes (the normalisation in inject_burst), T_acc is invariant to shape and magnitude
- ratio T_acc/T_perf = 19 to 24 for all shedding strategies
- backpressure: ratio 0.94 but 5x worse latency
- reweight: cuts error magnitude 58-75%, never duration
- repair: T_acc 600 -> 60 s for 464 worker-s; 3.7x more cost-efficient than rebuild
- spike burst at 4x: 4 of 5 seeds produced NO SLA breach (T_perf 0); the 5th gave 21 s. All 5 carried the full 600 s accuracy debt
- Bengaluru reproduces T_acc 600, ratio 19

KNOWN LIMITATION, and the reason for Phase II:
T_perf in the simulator comes from a backlog model (delay = backlog / capacity),
not measured latency. T_acc does not depend on that model. Phase II must produce
MEASURED latency from a real Kafka + Flink pipeline.
