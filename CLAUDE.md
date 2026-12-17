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
- T_acc tracks the window length (5/10/30 min -> 300/600/1752 s). The 30-minute shortfall (1752 vs 1800) is because T_acc is when error falls below tau, not when the last dropped event leaves the window: in a longer window the missing events are a smaller fraction of the total, so error dips under 5% up to one slide before the hole has fully scrolled out (docs/results.md). With total burst load held equal across shapes (the normalisation in inject_burst), T_acc is invariant to shape and magnitude
- ratio T_acc/T_perf approximately 19 (5-seed means 18.5-19.4) for every shedding strategy except backpressure (below)
- backpressure: ratio 0.94 but 5x worse latency
- reweight: cuts error magnitude 58-75%, never duration
- repair: T_acc 600 -> 60 s for 62.8 ± 5.9 worker-s; 10.1 ± 1.0x more cost-efficient than rebuild (5-seed means, capacity 2.98/s, slice start 2024-01-15 10:00, random shedding; seed 42 alone gives 65.1 worker-s and 9.7x. At the original capacity 2.16/s on the 2024-01-01 slice, seed 42: 460.6 worker-s and 3.8x, see docs/phase1_reproduction.md)
- spike burst at 4x: T_perf 0 on 4 of 5 seeds (the 5th gave 21 s), meaning latency was back under the SLA by burst end, though p95 exceeded the SLA during the burst on all 5 seeds (peak 3.8-7.2 s). All 5 carried the full 600 s accuracy debt
- Bengaluru reproduces T_acc 600, ratio 19

KNOWN LIMITATION, and the reason for Phase II:
T_perf in the simulator comes from a backlog model (delay = backlog / capacity),
not measured latency. T_acc does not depend on that model. Phase II must produce
MEASURED latency from a real Kafka + Flink pipeline.
