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
