# Results

*(Tables T1–T6 and figures F1–F7 are added by `src/analysis/final_results.py`; this file
currently holds the findings written so far.)*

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

## Provisioning dependency of repair versus rebuild

The cost advantage of repair over rebuild depends on how heavily the system is overloaded.
Repair is 3.8 times more cost-efficient than rebuild at capacity 2.16 events/s (the original
2024-01-01 slice, 13,790 events) and 9.7 times at 2.98 events/s (the 2024-01-15 10:00 slice,
8,690 events), because repair's cost scales with the number of dropped events while
rebuild's scales with the number of events in the window: the efficiency ratio is
(window events / 300 s saved) / (dropped events / 540 s saved), which is 2,077 / 995 x 1.8
in the first case and 1,041 / 194 x 1.8 in the second (rows in
`results/old_config_repair_cost.csv` and the `compare_recovery.py` output). A sweep of
`capacity_mult` on a fixed slice, to map the ratio as a function of provisioning, is future
work and has not been run.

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
