# Results

Everything below comes from the CSVs in `results/` (the file for each table is named
beside it) and the figures in `figures/`. Unless a section says otherwise, the setup is:
NYC yellow-taxi trips, two hours from 2024-01-15 10:00; a 5x step burst for 2 minutes at
minute 30, whose extra events are resampled from the burst window; a 10-minute sliding window
with a 1-minute slide; the top 20 keys; capacity set to 3x the pre-burst arrival rate
(2.98 events/s) with a 5-second token bucket; tau = 5%, met for 3 consecutive windows; SLA
p95 latency of 2 s sustained for 30 s; five seeds (42 to 46), shown as mean ± standard
deviation. **T_perf is the simulator's modelled latency, not a measured one** (see
`docs/limitations.md`).

## Shedding strategy and recovery strategy (T1)

Table T1 (`results/T1_shedding_x_recovery.csv`) crosses the five shedding strategies with the
four recovery strategies. Figures: `figures/sim_shedding.png` (error against time by shedding
strategy) and `figures/sim_recovery.png` (by recovery strategy).

| shedding     | recovery   |   seeds | T_acc (s)   | T_perf (s, simulated) | ratio (simulated, upper bound) | peak error    | area (err·s)   |
|:-------------|:-----------|--------:|:------------|:-------------|:-------------|:--------------|:---------------|
| backpressure | resume     |       5 | 120 ± 0     | 127.4 ± 0.5  | 0.94 ± 0.00  | 0.205 ± 0.009 | 31.7 ± 1.0     |
| backpressure | hold       |       5 | 120 ± 0     | 127.4 ± 0.5  | 0.94 ± 0.00  | 0.205 ± 0.009 | 31.7 ± 1.0     |
| backpressure | repair     |       5 | 120 ± 0     | 127.4 ± 0.5  | 0.94 ± 0.00  | 0.205 ± 0.009 | 31.7 ± 1.0     |
| backpressure | rebuild    |       5 | 120 ± 0     | 127.4 ± 0.5  | 0.94 ± 0.00  | 0.205 ± 0.009 | 31.7 ± 1.0     |
| random       | resume     |       5 | 600 ± 0     | 26.2 ± 15.8  | 18.94 ± 4.02 | 0.197 ± 0.011 | 118.1 ± 9.9    |
| random       | hold       |       5 | 600 ± 0     | 25.8 ± 15.4  | 19.16 ± 3.82 | 0.206 ± 0.017 | 134.2 ± 10.7   |
| random       | repair     |       5 | 60 ± 0      | 26.2 ± 15.8  | 1.89 ± 0.40  | 0.197 ± 0.011 | 26.3 ± 1.0     |
| random       | rebuild    |       5 | 300 ± 0     | 26.2 ± 15.8  | 9.47 ± 2.01  | 0.197 ± 0.011 | 68.7 ± 4.9     |
| reweight     | resume     |       5 | 588 ± 27    | 26.2 ± 15.8  | 18.52 ± 4.35 | 0.084 ± 0.015 | 54.4 ± 7.0     |
| reweight     | hold       |       5 | 600 ± 0     | 25.8 ± 15.4  | 19.16 ± 3.82 | 0.083 ± 0.013 | 59.7 ± 5.7     |
| reweight     | repair     |       5 | 60 ± 0      | 26.2 ± 15.8  | 1.89 ± 0.40  | 0.197 ± 0.011 | 26.3 ± 1.0     |
| reweight     | rebuild    |       5 | 300 ± 0     | 26.2 ± 15.8  | 9.47 ± 2.01  | 0.197 ± 0.011 | 68.7 ± 4.9     |
| ratelimit    | resume     |       5 | 600 ± 0     | 31.0 ± 0.0   | 19.35 ± 0.00 | 0.194 ± 0.015 | 117.1 ± 8.2    |
| ratelimit    | hold       |       5 | 600 ± 0     | 31.0 ± 0.0   | 19.35 ± 0.00 | 0.194 ± 0.015 | 117.1 ± 8.2    |
| ratelimit    | repair     |       5 | 60 ± 0      | 31.0 ± 0.0   | 1.94 ± 0.00  | 0.194 ± 0.015 | 25.9 ± 1.4     |
| ratelimit    | rebuild    |       5 | 300 ± 0     | 31.0 ± 0.0   | 9.68 ± 0.00  | 0.194 ± 0.015 | 68.1 ± 4.4     |
| value        | resume     |       5 | 600 ± 0     | 31.0 ± 0.0   | 19.35 ± 0.00 | 0.193 ± 0.007 | 116.7 ± 3.8    |
| value        | hold       |       5 | 600 ± 0     | 31.0 ± 0.0   | 19.35 ± 0.00 | 0.193 ± 0.007 | 116.7 ± 3.8    |
| value        | repair     |       5 | 60 ± 0      | 31.0 ± 0.0   | 1.94 ± 0.00  | 0.193 ± 0.007 | 26.0 ± 0.2     |
| value        | rebuild    |       5 | 300 ± 0     | 31.0 ± 0.0   | 9.68 ± 0.00  | 0.193 ± 0.007 | 67.9 ± 1.6     |

Without recovery, every strategy that sheds events carries the full accuracy debt: T_acc is
600 s, one window length, while the simulated T_perf is 26 to 31 s, so the simulated ratio is
about 19. **That 19 is an upper bound, not the ratio.** The backlog model behind T_perf assumes
zero idle latency, whereas the real pipeline idles at 1.4 to 1.7 s against the 2 s SLA, and its
effective service rate is below nominal capacity; measured at 1x, T_perf is about twice the
simulated value and the ratio roughly half (4.3 and 5.6 against 10.3 and 10.0 simulated on the
same short configuration; see the T6S section). The simulated figures in this table are correct
for what the simulator models and are unchanged; the 1x measurement is the honest figure for the
ratio, with the caveats given there (20-minute slice, 5-minute window, one run per strategy, not
run on the main configuration). Choosing which
events to drop changes how wrong the result is, not for how long: `reweight` cuts the peak
relative error from about 0.2 to 0.084 by scaling surviving events up, but its T_acc stays at
588 ± 27 s. Backpressure is the control: it sheds nothing, so its error comes only from delay,
T_acc (120 s) is shorter than T_perf (127 s), and the ratio is 0.94; it pays for that with a
latency recovery four to five times slower than the dropping strategies (127 s against 26 to 31 s).
The only things that shorten the debt are the recovery strategies that replay data:
`repair` brings T_acc to 60 s and `rebuild` to 300 s, while `hold` makes no difference.

Two features of the table are consequences of the simulator's definitions and not findings. The
backpressure rows are identical across all four recoveries, because backpressure drops nothing,
so repair and rebuild have nothing to replay (and `hold` is skipped for it). The `reweight` rows
under `repair` and `rebuild` equal the `random` rows, because the simulator sets every weight
to 1 when dropped events are replayed, so reweighting is discarded in those rows.

## What repair costs (T2)

Table T2 (`results/T2_recovery_cost.csv`) prices each recovery strategy. Worker-seconds are the
events replayed divided by the capacity: repair replays the dropped events and rebuild replays
the whole window. The cost per second saved is worker-seconds divided by the T_acc saved against
`resume`. The first block is the default configuration (five seeds); the second is the original
Phase I configuration (the 2024-01-01 slice, capacity 2.16/s, one seed), which reproduces the
numbers first recorded in `CLAUDE.md` (see `docs/phase1_reproduction.md`).

| configuration                                     | recovery                  | T_acc (s)   | T_acc saved (s)   | replayed events   | worker-s    | cost per s saved   |
|:--------------------------------------------------|:--------------------------|:------------|:------------------|:------------------|:------------|:-------------------|
| capacity 2.98/s, slice 2024-01-15 10:00 (5 seeds) | resume                    | 600 ± 0     | 0 ± 0             | 0 ± 0             | 0.0 ± 0.0   | n/a                |
| capacity 2.98/s, slice 2024-01-15 10:00 (5 seeds) | hold                      | 600 ± 0     | 0 ± 0             | 0 ± 0             | 0.0 ± 0.0   | n/a                |
| capacity 2.98/s, slice 2024-01-15 10:00 (5 seeds) | repair                    | 60 ± 0      | 540 ± 0           | 187 ± 18          | 62.8 ± 5.9  | 0.12 ± 0.01        |
| capacity 2.98/s, slice 2024-01-15 10:00 (5 seeds) | rebuild                   | 300 ± 0     | 300 ± 0           | 1041 ± 0          | 349.7 ± 0.0 | 1.17 ± 0.00        |
| capacity 2.98/s, slice 2024-01-15 10:00 (5 seeds) | rebuild/repair efficiency |             |                   |                   |             | 10.1 ± 1.0x        |
| capacity 2.16/s, slice 2024-01-01 (seed 42)       | resume                    | 600         | 0                 | 0                 | 0.0         |                    |
| capacity 2.16/s, slice 2024-01-01 (seed 42)       | hold                      | 720         | -120              | 0                 | 0.0         | -0.00              |
| capacity 2.16/s, slice 2024-01-01 (seed 42)       | repair                    | 60          | 540               | 995               | 460.6       | 0.85               |
| capacity 2.16/s, slice 2024-01-01 (seed 42)       | rebuild                   | 300         | 300               | 2077              | 961.6       | 3.21               |
| capacity 2.16/s, slice 2024-01-01 (seed 42)       | rebuild/repair efficiency |             |                   |                   |             | 3.8x               |

Repair removes 540 of the 600 seconds of debt for about 63 worker-seconds, 0.12 per second
saved, while rebuild removes 300 seconds for about 350 worker-seconds, 1.17 per second saved.
Repair is therefore about 10 times more cost-efficient than rebuild at this provisioning
(10.1 ± 1.0 across seeds; 9.7 on seed 42 alone). `hold` buys nothing, and in the original
configuration it is worse than doing nothing (T_acc 720 s against 600 s).

**Dependence on provisioning.** The cost advantage of repair over rebuild depends on how heavily the system is overloaded.
Repair is 3.8 times more cost-efficient than rebuild at capacity 2.16 events/s (the original
2024-01-01 slice, 13,790 events) and 9.7 times at 2.98 events/s on seed 42 (10.1 on the five-seed mean; the
2024-01-15 10:00 slice, 8,690 events), because repair's cost scales with the number of dropped events while
rebuild's scales with the number of events in the window: the efficiency ratio is
(window events / 300 s saved) / (dropped events / 540 s saved), which is 2,077 / 995 x 1.8
in the first case and 1,041 / 194 x 1.8 in the second (rows in
`results/old_config_repair_cost.csv` and the `compare_recovery.py` output). A sweep of
`capacity_mult` on a fixed slice, to map the ratio as a function of provisioning, is future
work and has not been run.

## T_acc tracks the window length, and falls slightly short in long windows

**Finding.** T_acc follows the window length W: 300, 600 and about 1752 s for 5-, 10- and
30-minute windows. It is not exactly W. T_acc is the time at which the error first falls
under tau, not the time at which the last dropped event leaves the window. How far T_acc
falls short of W depends on how large the hole is relative to the window.

**Why.** At burst end the dropped events make up a share of the window's events that
shrinks as the window grows: 25% for 5 minutes, 18% for 10 and 8.5% for 30 (peak relative
error 0.275, 0.197 and 0.092). The hole scrolls out over the two minutes the burst lasted,
so the error falls to tau before the last dropped event leaves. In the 30-minute window
the peak error is only about twice tau, so the crossing happens almost a full slide early.
In the 5-minute window the error is still three times tau one slide before the hole is
gone, so it crosses in the last slide. Reproduce with
`python src/analysis/window_shortfall.py` (rows in `results/window_shortfall.csv`; five
seeds, `random` shedding, `resume` recovery).

| window | slide | T_acc per seed (s) | mean shortfall from W (s) | error one slide before the hole is gone (tau = 0.05) |
|---|---|---|---|---|
| 5 min | 60 s | 300, 300, 300, 300, 300 | 0 | 0.168 |
| 5 min | 15 s | 300, 300, 285, 300, 300 | 3 | 0.059 |
| 10 min | 60 s | 600, 600, 600, 600, 600 | 0 | 0.115 |
| 10 min | 15 s | 585, 585, 585, 585, 570 | 18 | 0.033 |
| 30 min | 60 s | 1800, 1740, 1740, 1740, 1740 | 48 | 0.042 |
| 30 min | 15 s | 1755, 1740, 1740, 1740, 1725 | 60 | 0.011 |

**Reading the table.** Two effects combine. The shortfall grows with the window length
(3, 18 and 60 s at a 15-second slide) as the hole becomes a smaller share of the window.
The one-minute slide then rounds it to a multiple of 60 s, which hides it for the 5- and
10-minute windows, where the error one slide early is still above tau, and shows it for
the 30-minute window, where the error one slide early is already below tau on four of
five seeds. The 1752 s in the headline table is therefore four runs at 1740 s and one at
1800 s. The statement for the report is that T_acc tracks the window length to within
one slide, and that the finer the slide and the longer the window, the more the exact
crossing precedes W.

## Burst-load normalisation: why T_acc invariance needs it

**Finding.** "T_acc does not depend on the shape of the burst" is only true if every shape
delivers the same total extra load. `inject_burst` therefore rescales each shape's excess
profile so that its mean excess is `mult - 1`, the value a step burst has by construction.
Without that rescaling the shapes carry different amounts of load, and T_acc then measures
how much load a shape happened to deliver, not what the window does to it.

**What happens without it.** The burst profiles for ramp, spike and sawtooth rise above 1
only part of the time, so their mean excess is about half a step's. Before the rescaling
they injected 222 extra events against the step's 444, and the accuracy debt shrank or
vanished with them. Five seeds (42-46), 5x burst, `random` shedding, 10-minute window,
`resume` recovery. Each cell lists T_acc in seconds, one value per seed; the last column is
mean peak relative error. Reproduce with `python src/analysis/normalisation_check.py`
(raw rows in `results/normalisation_check.csv`).

| shape | extra events | T_acc without rescaling | T_acc with rescaling | peak error without -> with |
|---|---|---|---|---|
| step | 444 -> 444 | 600, 600, 600, 600, 600 | 600, 600, 600, 600, 600 | 0.197 -> 0.197 |
| ramp | 222 -> 444 | 60, 60, 60, 60, 60 | 600, 600, 600, 600, 600 | 0.061 -> 0.227 |
| spike | 222 -> 444 | 600, 0, 540, 600, 540 | 600, 600, 600, 600, 600 | 0.058 -> 0.226 |
| sawtooth | 222 -> 444 | 0, 60, 60, 0, 0 | 600, 600, 600, 600, 600 | 0.049 -> 0.215 |

The step row is identical before and after, which is the expected check: its excess is
already `mult - 1`, so the rescaling factor is 1. For the other three shapes, the
unscaled versions are not even consistent across seeds (a spike gives 600 on some seeds and
0 on another), because a half-sized burst sits near the 5% error threshold and tips either
way. With equal load all four shapes give exactly one window length, 600 s. The invariance
claim in the report must therefore carry its condition: with total burst load held equal
across shapes, T_acc is invariant to shape and magnitude.

## Spike bursts: T_perf is measured from the end of the burst

T_perf counts seconds from the end of the burst until p95 latency has stayed under the SLA
for 30 s. A value of 0 means latency was already under the SLA when the burst ended. It
does not mean the SLA was met during the burst. For spike bursts the two differ sharply.
Five seeds, `random` shedding, `resume` recovery (`python src/analysis/spike_check.py`,
raw rows in `results/spike_burst_latency.csv`; the burst lasts 120 s):

| magnitude | T_perf per seed (s) | peak p95 during burst (s) | seconds over the 2 s SLA during the burst |
|---|---|---|---|
| 4x | 0, 21, 0, 0, 0 | 4.14, 7.22, 4.14, 4.09, 3.84 | 56, 90, 71, 80, 40 |
| 5x | 23, 27, 0, 5, 10 | 7.34, 8.01, 3.65, 4.24, 4.39 | 99, 99, 49, 99, 99 |
| 6x | 18, 27, 4, 0, 26 | 5.79, 8.68, 3.47, 4.12, 8.30 | 100, 100, 89, 72, 100 |
| 10x | 36, 23, 0, 30, 22 | 10.21, 3.89, 4.82, 7.01, 4.94 | 105, 107, 90, 108, 106 |

At 4x, four of five seeds have T_perf 0, and every one of them still breached the SLA for
40 to 90 seconds of the burst. All of these runs carry T_acc = 600 s. The accurate form of
the monitoring blind spot is therefore that a latency alert on the post-burst state clears
at the moment the burst ends, while the window stays wrong for a full window length. It is
not that latency stayed healthy throughout.

**How the headline figure (F5) is drawn.** The message is that the alert clears 600 s
before the problem does, not that the burst went unseen. The figure plots p95 latency and
relative error against time after the burst on twin axes, with the SLA (2 s) and the
accuracy threshold tau (5%) each marked as a horizontal line, and marks the moment each
quantity crosses back under its line: latency at or before the burst's end, error a full
window length later. The latency excursion during the burst stays visible in the plot.

## Bengaluru against NYC (T5)

Table T5 (`results/T5_nyc_vs_blr.csv`; Bengaluru runs in `results/T5_blr_runs.csv`) runs the same
simulator on the Bengaluru stream (two hours from 2023-06-05 13:00, 7,763 events,
capacity 3.17/s, 16 roads) with `resume` recovery. Figure: `figures/blr_shedding.png`; the
synthetic-stream validation is `figures/blr_synthetic_validation.png`.

| shedding     | dataset   | T_acc (s)   | T_perf (s)   | ratio        | peak error    | dropped   |
|:-------------|:----------|:------------|:-------------|:-------------|:--------------|:----------|
| backpressure | NYC       | 120 ± 0     | 127.4 ± 0.5  | 0.94 ± 0.00  | 0.205 ± 0.009 | 0 ± 0     |
| backpressure | Bengaluru | 120 ± 0     | 145.0 ± 0.0  | 0.83 ± 0.00  | 0.221 ± 0.000 | 0 ± 0     |
| random       | NYC       | 600 ± 0     | 26.2 ± 15.8  | 18.94 ± 4.02 | 0.197 ± 0.011 | 187 ± 18  |
| random       | Bengaluru | 600 ± 0     | 31.8 ± 2.4   | 18.95 ± 1.42 | 0.223 ± 0.004 | 238 ± 9   |
| reweight     | NYC       | 588 ± 27    | 26.2 ± 15.8  | 18.52 ± 4.35 | 0.084 ± 0.015 | 187 ± 18  |
| reweight     | Bengaluru | 444 ± 250   | 31.8 ± 2.4   | 13.87 ± 8.01 | 0.060 ± 0.009 | 238 ± 9   |
| ratelimit    | NYC       | 600 ± 0     | 31.0 ± 0.0   | 19.35 ± 0.00 | 0.194 ± 0.015 | 187 ± 1   |
| ratelimit    | Bengaluru | 600 ± 0     | 31.0 ± 0.0   | 19.35 ± 0.00 | 0.220 ± 0.000 | 238 ± 0   |
| value        | NYC       | 600 ± 0     | 31.0 ± 0.0   | 19.35 ± 0.00 | 0.193 ± 0.007 | 187 ± 1   |
| value        | Bengaluru | 600 ± 0     | 31.0 ± 0.0   | 19.35 ± 0.00 | 0.220 ± 0.000 | 238 ± 0   |

The two datasets give the same picture: for `random`, `ratelimit` and `value` T_acc is 600 s on
both and the simulated ratio is about 19 (an upper bound; see above), and backpressure is the only strategy with a ratio below 1
(0.94 on NYC, 0.83 on Bengaluru). `reweight` is the exception: on Bengaluru its T_acc is
444 ± 250 s, unstable across seeds, because its residual error sits close to tau. The
generalisation holds with the caveats that the Bengaluru stream is synthesised from daily
aggregates and was run in one configuration only (`docs/limitations.md`).

## Simulated against measured: drop counts (T6)

Phase II ran the same experiment through a real Kafka + Flink pipeline, with shedding inside a
Flink operator. Table T6 (`results/T6_sim_vs_flink_drops.csv`) compares the number of events
dropped. The cluster column is one run per strategy (seed 42); "operator logic offline" runs the
same operator class on the same stream outside the cluster for five seeds
(`results/estimator_diagnostic.json`). The measured T_acc and T_perf, for recovery = resume only, follow in the next section.

| strategy     |   simulator, seed 42 | simulator, 5 seeds   |   Flink cluster, seed 42 | operator logic offline, 5 seeds   |   Flink - simulator (seed 42) | Flink vs simulator mean   |
|:-------------|---------------------:|:---------------------|-------------------------:|:----------------------------------|------------------------------:|:--------------------------|
| backpressure |                    0 | 0.0 ± 0.0            |                        0 | 0.0 ± 0.0                         |                            +0 | 0                         |
| random       |                  194 | 187.0 ± 17.6         |                      159 | 153.0 ± 4.6                       |                           -35 | -15%                      |
| reweight     |                  194 | 187.0 ± 17.6         |                      159 | 153.0 ± 4.6                       |                           -35 | -15%                      |
| ratelimit    |                  188 | 186.8 ± 0.8          |                      188 | 186.8 ± 0.8                       |                            +0 | +1%                       |
| value        |                  188 | 186.8 ± 0.8          |                      189 | 187.6 ± 1.5                       |                            +1 | +1%                       |

The strategies that decide from the token bucket alone, `ratelimit` and `value`, drop the same
number of events as the simulator to within one. The probabilistic strategies, `random` and
`reweight` (which share one drop mask in the operator), drop 15% fewer. That gap is not noise
or tuning: it is the estimator lag analysed below. Ground-truth window counts from the Flink
job match the simulator's exactly (2,220 cells, no differences), so the two systems count the
same thing and the difference is in the shedding.

## Simulated against measured: T_acc, T_perf, ratio (T6, F7)

Built only from the existing A3 runs (recovery = resume, seed 42, one run per strategy), with
`metrics.py`. Error per window = `window_error` of each strategy's `weighted` counts against
the `backpressure` run's `count` (ground truth), top-20 keys, windows ending 10:10 to 12:00.
Tables: `results/T6_sim_vs_measured.csv`, `results/T6_measured_latency.csv`; measured error
series: `results/flink_error_<strategy>.csv`; figure: `figures/F7_sim_vs_flink_error_random.png`.
Simulator cells are seed 42, with the 5-seed mean ± std in brackets.

| strategy  | T_acc sim | T_acc measured | T_perf sim | T_perf measured (window) | ratio sim | ratio measured | peak error sim | peak error measured |
|:----------|:----------|---------------:|:-----------|-------------------------:|:----------|---------------:|:---------------|--------------------:|
| random    | 600 (600 ± 0) | 600 | 25 (26.2 ± 15.8) | 60 | 24.0 (18.9 ± 4.0) | 10.0 | 0.203 (0.197 ± 0.011) | 0.149 |
| reweight  | 600 (588 ± 27) | 600 | 25 (26.2 ± 15.8) | 60 | 24.0 (18.5 ± 4.4) | 10.0 | 0.081 (0.084 ± 0.015) | 0.094 |
| ratelimit | 600 (600 ± 0) | 600 | 31 (31.0 ± 0.0) | 60 | 19.4 (19.4 ± 0.0) | 10.0 | 0.206 (0.194 ± 0.015) | 0.191 |
| value     | 600 (600 ± 0) | 600 | 31 (31.0 ± 0.0) | 0  | 19.4 (19.4 ± 0.0) | n/a  | 0.199 (0.193 ± 0.007) | 0.185 |

**Measured T_acc is 600 s for all four strategies.** On a real Kafka + Flink pipeline the
windowed result stays wrong for one window length after the burst ends, exactly as in the
simulator. This is the central claim confirmed on real infrastructure (one seed per strategy).
F7 shows the two error curves for `random`: same shape and same exit time (error back to zero
10 minutes after burst end), but the measured plateau is lower (0.149 against 0.203) because
the operator dropped fewer events (159 against 194, the estimator-lag finding above).
`reweight` is the reverse, 0.094 measured against 0.081 simulated; one seed each, so the
sign of that difference is not established.

**Measured T_perf cannot be compared with the simulated one. Report both readings.**

1. *Latency definition.* The per-(window, key) latency in `flink_latency_*.csv` is dominated
   by key sparsity: a key's latest event can be minutes old, so its pre-burst p95 across keys is
   about 9.6 s and T_perf is undefined. The usable window-level latency (emit time minus the
   newest event in the window, i.e. the minimum over keys) exists only once per window, so its
   resolution is 1 minute. The "60" in the table is therefore the first window after the burst,
   not a 60 s measurement, and the ratio of 10.0 is 600/60 by construction. Do not read it as
   a finding. A per-event rolling-30 s p95 (1 s resolution) gives T_perf 0 for all four.
2. *Units.* The replay runs at 60x, so 2 s of SLA in simulated time is about 33 ms of wall
   time, below the pipeline's noise floor (baseline window latency 0.34 to 0.37 wall s).
   In **wall seconds** the measured pipeline is *better* than the simulator: peak window latency
   1.7 to 2.7 s, at most 7 of 111 windows above 2 s, per-event p95 peaks of 1.1 to 1.8 s,
   T_perf 0 at event resolution against 25 to 31 s simulated. In **simulated seconds** (x60) the
   measured delays peak at 100 to 165 s against a modelled peak p95 of about 4 s, far worse.
   Which reading applies depends on whether the 60x compression is treated as part of the
   system; it is not resolved here.
3. *Estimator lag in the headline metrics.* The prediction that `random` and `reweight`, by
   under-shedding, would leave more backlog than the simulator is **not borne out** in measured
   peak latency: `ratelimit`, which sheds exactly as many events as the simulator, peaks higher
   (window 2.27 s, event 1.84 s) than `random` (2.74 s, 1.65 s) or `reweight` (2.48 s, 1.52 s) on
   the event measure, and lower on the window measure. With one seed each and 1-minute window
   resolution this is noise-level; no conclusion either way.

Measured latency table (`results/T6_measured_latency.csv`):

| strategy | baseline window latency (wall s) | peak window latency (wall s) | peak x60 (sim s) | peak per-event p95 (wall s) |
|:--|--:|--:|--:|--:|
| random | 0.37 | 2.74 | 165 | 1.65 |
| reweight | 0.37 | 2.48 | 149 | 1.52 |
| ratelimit | 0.36 | 2.27 | 136 | 1.84 |
| value | 0.34 | 1.67 | 100 | 1.06 |

## 1x short-slice comparison: T_perf in matching units (T6S)

To remove the 60x time compression, `random` and `ratelimit` were re-run at **1x** (wall time =
event time, so the 2 s SLA is the same unit on both sides) on a short slice: NYC 2024-01-15
10:00, 20 event-minutes, window 5 min, slide 30 s, 5x step burst at minute 8 for 2 min,
capacity 3x pre-burst rate (3.03 events/s), seed 42, recovery = resume. The simulator was run on
the identical config. One run per strategy. Table: `results/T6S_short_1x.csv`; code: `T6S` in
`final_results.py`; profile: `src/flink/profiles.py` (`--profile short`).
Measured T_perf = `t_perf` of the per-event rolling-30 s p95 of produce-to-processed latency (1 s
resolution), SLA 2 s, 30 s hold. Measured error is against the simulator's un-shed counts (no
backpressure run at 1x; the 2-hour run showed the Flink truth job equals them exactly).

| | random sim | random measured | ratelimit sim | ratelimit measured |
|:--|--:|--:|--:|--:|
| T_acc (s) | 300 | **300** | 300 | **300** |
| T_perf (s) | 29 | **70** | 30 | **54** |
| ratio T_acc/T_perf | 10.3 | 4.3 | 10.0 | 5.6 |
| events dropped | 142 | 87 | 141 | 141 |
| peak error | 0.222 | 0.140 | 0.219 | 0.210 |
| peak p95 latency (s) | 6.2 | 35.7 | 4.0 | 18.3 |

What this shows, as measured:

- **T_acc = 300 s = W on both strategies**, matching the simulator. The measured error curve is
  not noisy: 12 consecutive windows above tau, then exactly 0 from 300 s after burst end on.
  (The expected extra noise from ~20 events per key per window did not appear in the tail;
  the plateau is fairly flat, 0.134 to 0.140 for `random`, 0.20 to 0.21 for `ratelimit`.)
- **T_perf is measured in the same units now, and is worse than simulated**: 70 s and 54 s
  against 29 s and 30 s. The real pipeline's backlog is far larger than the model's
  (peak p95 18 to 36 s against 4 to 6 s), i.e. the effective service rate is below the nominal
  capacity, as found for the 60x runs. Consequently the measured ratio T_acc / T_perf is 4 to
  6, not 10. The qualitative claim stands (the latency alert clears in about a minute while
  accuracy stays wrong for a full 5-minute window), but the factor is smaller than the
  simulator says.
- **The pipeline's own latency floor is about 1.4 to 1.7 s** in steady state (and 2.5 s in the
  first minute, a cold-start effect), against ~0 in the simulator. That leaves only about 0.3 to
  0.6 s of headroom to the 2 s SLA, which lengthens measured T_perf independently of backlog.
- **Estimator lag shows in the headline metrics here**, unlike in the 60x runs. `random` dropped
  87 events against 141 for `ratelimit` (simulator: 142 and 141), left a peak p95 of 35.7 s
  against 18.3 s, and took 70 s against 54 s to recover, while having lower peak error (0.140
  against 0.210). `ratelimit` sheds exactly as the simulator does, so it is the control. This
  is the predicted direction (under-shedding leaves more backlog), but it is one run per
  strategy and the T_perf difference is 16 s; treat it as consistent with the mechanism, not
  as proof. The under-shedding is larger on this sparse slice (-39% against -15% on the
  2-hour slice).
- `results/flink_run_log.csv`: the new rows carry an added `profile` column (`short`); older
  rows have it empty.

## Estimator lag: why probabilistic shedding does not transfer from simulation to a streaming operator

**Finding.** Two of the five shedding strategies (`random` and `reweight`, which share one
drop mask) cannot be implemented in a streaming operator as the simulator defines them,
and the operator version sheds measurably less. The other two load-shedding strategies
that decide per event (`ratelimit` and `value`) transfer exactly.

**The oracle assumption.** The simulator's `random` strategy keeps each event with
probability `a / n`, where `a` is the number of events the token bucket allows in that
second and `n` is the number of events that actually arrive in that second. The simulator
knows `n` because it has the whole second's events in a DataFrame before it decides
anything. An operator does not. It sees events one at a time and must decide on the first
event of a second without knowing how many more will follow.

**What the operator does instead.** The streaming operator estimates `n` with the previous
second's arrival count. This is the best a causal operator can do without extra signal, and
it is worst exactly when it matters most: at burst onset, where arrivals jump from about 1
to about 5 events per second. For the first seconds of the burst the estimate is several
times too low, so the keep probability `allow / n_estimate` is several times too high and
the operator admits events it should have shed. In the 120-second burst window of the
reference run (seed 42, 555 arrivals) the operator admitted 396 events, where the
simulator's deterministic bucket allows an expected 367 and the oracle version of the
operator admits 378.

**Direction of the effect.** The operator drops fewer events than the simulator, so
accuracy loss is smaller and the extra events it admits are load the system must still
serve. The damage moves from accuracy toward latency: admitting events the bucket would
have refused feeds the queue that the bucket exists to protect. That latency consequence
is a prediction from the admitted-event counts above. Whether it appears in measured
latency is tested in the simulated-versus-measured comparison
(`src/analysis/compare_sim_vs_flink.py`), not asserted here.

**The contrast.** `ratelimit` and `value` admit events against the number of tokens in the
bucket (first-come for `ratelimit`, priority for `value`) and never turn `n` into a keep
probability. `ratelimit` needs no estimate at all and matches the simulator exactly. The
streaming `value` strategy reserves tokens for high-priority events using the previous
second's high-priority count, so it does use an estimate, but the estimate mainly decides which
events are admitted, and the bucket still caps how many.
It matches the simulator to within 3 events per seed (mean 187.6 against 186.8). The
difference from `random` is that the bucket, not the estimate, fixes the number admitted.

**Evidence.** Offline replay of the same operator class on the same 8,690-event stream,
five seeds (42–46), for the drop count over the whole 2-hour slice. The stream is rebuilt
per seed, as in the simulator. Reproduce with `python src/flink/estimator_diagnostic.py`
(raw numbers in `results/estimator_diagnostic.json`).

| variant | dropped, mean ± std | per seed |
|---|---|---|
| simulator `random` | 187.0 ± 17.6 | 194, 164, 211, 188, 178 |
| operator `random`, as built (previous-second estimate) | 153.0 ± 4.6 | 159, 150, 154, 147, 155 |
| operator `random`, oracle `n` (diagnostic only) | 175.4 ± 4.4 | 177, 182, 175, 171, 172 |
| operator `random`, oracle `n` + simulator's bucket-spending rule | 187.6 ± 8.6 | 199, 194, 183, 184, 178 |
| simulator `ratelimit` | 186.8 ± 0.8 | 188, 187, 186, 186, 187 |
| operator `ratelimit` | 186.8 ± 0.8 | 188, 187, 186, 186, 187 |
| simulator `value` | 186.8 ± 0.8 | 188, 187, 186, 186, 187 |
| operator `value` | 187.6 ± 1.5 | 189, 189, 186, 186, 188 |

**Decomposition of the gap.** The operator sheds 34 fewer events than the simulator on
average (153.0 against 187.0). Supplying the true per-second count recovers about 22 of
them (65%): that is the estimator lag. Making the operator also spend the bucket the way
the simulator does recovers the remaining 12 (35%), after which the two agree within noise
(187.6 against 187.0). The two variants use the same random-number draw order, so the
second step isolates the bucket-spending rule: the simulator spends the deterministic
`a = min(n, floor(bucket))` each second, while the operator spends only the tokens of
events it actually admitted. The spending difference is also a consequence of the
simulator seeing the whole second at once.

**Reading the numbers.** The simulator's own spread for `random` is large (standard
deviation 17.6 across seeds, against 4.6 for the operator), so a single-seed comparison
(194 against 159) overstates the gap by chance; the mean difference of 34 is about four
standard errors of the simulator mean. The reason the simulator's spread is wider than the
operator's has not been investigated.

**Consequence for the report.** The oracle version stays in the simulator as the idealised
upper bound on what probabilistic shedding can do. The operator version is what a real
streaming system can achieve. The difference between them, which is not closeable by
tuning, is the result: a strategy that is well defined on a batch of events in a
simulator is not well defined on a stream, and the cost of that is paid in load admitted
during the burst.

## Method note: cold-JVM handling for measured latency

Measured latency is the point of the Flink runs, so start-up effects have to be kept out
of it. The cluster's TaskManagers are restarted before every run, because each job leaks
direct memory in them and a series of jobs ends in an out-of-memory crash. A freshly
restarted JVM has not compiled its hot paths yet, so the first job after a restart is
slower for reasons that have nothing to do with shedding. Two measures are used together:

1. **A throwaway warmup job after every restart.** It runs the same operator chain on a
   separate topic for 15 event-minutes of the stream (about 15 seconds at 60x), and its
   output is discarded. This warms the TaskManager JVM.
2. **The first 10 event-minutes of every run are excluded from latency analysis.** Each
   job starts a new Python worker process, and a JVM warmup does not warm that. In an
   early run the first few minutes of event time carried a start-up backlog (about 1.3 s
   of wall-clock latency draining to about 30 ms), so the pre-burst latency baseline and
   T_perf use only events and windows from 10 minutes in, which is also where the first
   full 10-minute window ends.

Every results CSV from a Flink run carries `run_order` and `run_started_utc` columns, and
`results/flink_run_log.csv` has one row per run, so an order effect can be checked if the
latency numbers look odd.

## Figures

| file | shows |
|---|---|
| `figures/sim_shedding.png` | relative error against time, by shedding strategy (recovery = resume) |
| `figures/sim_recovery.png` | relative error against time, by recovery strategy (random shedding) |
| `figures/F3_tacc_vs_window.png` | T_acc against window length with the y = W reference (F3) |
| `figures/F5_spike_latency_vs_error.png` | spike burst: p95 latency and error on a shared time axis (F5) |
| `figures/grid_window.png` | the Phase I version of the window-length sweep |
| `figures/blr_shedding.png` | Bengaluru: error against time by shedding strategy |
| `figures/blr_synthetic_validation.png` | Bengaluru synthetic stream against the source dataset |
