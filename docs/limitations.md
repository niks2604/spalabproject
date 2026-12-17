# Limitations

## What the central result is, and is not

**T_acc follows from sliding-window semantics. It is derivable, not an empirical
discovery.** A window of length W keeps an event until it ages out, so an event shed at
time t is missing from every window ending in [t, t+W). The accuracy debt therefore lasts
about one window length, and the simulator confirms a derivation that could be written down
in advance (T_acc of 300, 600 and 1752 s for 5-, 10- and 30-minute windows; a small shortfall
from W is explained in `docs/results.md`). The contribution is not the fact that T_acc
tracks W. It is three things built on it:

- **The metric.** T_acc, defined next to T_perf on the same footing, so accuracy recovery and
  performance recovery can be compared as two durations.
- **The cost comparison.** What it costs to repay the debt early: replaying the dropped
  events (repair) collapses T_acc to the replay lag for far fewer worker-seconds than
  recomputing the window (rebuild), by a factor that depends on provisioning (3.8x to 10x).
- **The monitoring blind spot.** A latency alert clears at about the burst's end while the
  windowed result stays wrong for a full window length. The spike case is the clearest
  example: the latency excursion is brief, yet the full 600 s debt remains.

## Phase II: measured T_acc, but T_perf is not comparable

A real Kafka + Flink pipeline was built and verified. For recovery = resume (one seed per
strategy) **measured T_acc is 600 s for random, reweight, ratelimit and value**, matching the
simulator (`results.md`, T6 and F7). What is *not* established:

- **Measured T_perf.** Per-(window, key) latency is dominated by key sparsity, the usable
  window-level latency has 1-minute resolution, and the 60x replay puts the 2 s SLA below the
  pipeline's noise floor in simulated time while the pipeline looks better than the simulator in
  wall time. The measured ratio (10.0) is an artifact of that resolution. The ratio
  T_acc / T_perf, and every claim about how soon the latency alert clears, therefore still rests
  on the modelled T_perf.
- **Recovery strategies (repair, rebuild, hold) in Flink were not built**, so the recovery
  comparison is simulator-only.
- One seed per strategy; the simulator side has five.

A 1x re-run on a short slice (`results.md`, T6S: `random` and `ratelimit`) puts measured T_perf
in the same units as the simulated one: 70 s and 54 s against 29 s and 30 s, with measured T_acc
equal to the simulated 300 s. So the simulator's T_perf (and hence the ratio, 10 simulated against
4 to 6 measured) is optimistic, because it models no pipeline latency floor and a service rate
equal to nominal capacity. That check is on a 20-minute, 5-minute-window slice with one run per
strategy, not on the main configuration.

Also established: the Flink ground-truth window counts match the simulator's exactly (111
windows x 20 keys), and the drop counts of `ratelimit` and `value` match within one event while
`random` and `reweight` shed about 15% fewer (the estimator-lag finding in `results.md`).

## Limits of the Flink measurements, for when they are used

- **Capacity is emulated.** The operator is a single-server queue that sleeps for the
  service time of each admitted event, so "capacity" is a modelled service rate, not a
  genuine resource limit of the cluster.
- **Time compression limits latency resolution.** The stream is replayed at 60x, so the
  simulator's 2 s SLA corresponds to about 33 ms of wall-clock time, close to the
  pipeline's own baseline latency and jitter. In the measured runs the median pre-burst per-event latency is tens of
  milliseconds (a few simulated seconds) and its p95 reaches about 0.2 s, and a cold-start
  transient in the first minutes of each run inflates it further. Any measured T_perf needs a baseline correction and a
  slower replay to be meaningful against a 2 s SLA.
- **One seed, no variance estimate.** Each strategy was run once (seed 42). Run-to-run
  variance of the measured latency was not measured, and the run order is recorded but an
  order effect was not checked.
- **Probabilistic shedding does not transfer.** `random` and `reweight` need the true
  arrival count of the current second, which a streaming operator does not have; see the
  estimator-lag section of `docs/results.md`.

## Data

- **The NYC results rest on one two-hour slice** (2024-01-15 10:00, 8,690 events with the
  burst), plus the original 2024-01-01 slice for the repair-cost comparison. The relationship
  between capacity, drops and repair cost was seen at two points only; a sweep of capacity
  on a fixed slice has not been run.
- **The burst is synthetic.** Extra events are drawn by resampling real events from the burst
  window (with replacement) and spreading them over the burst profile. Shapes are compared
  at equal total load; without that normalisation the shape comparison is not valid (see
  `results.md`).
- **The Bengaluru stream is synthesised from daily aggregates.** The source dataset has one
  row per road per day and no intra-day timestamps. The generator spreads each day's vehicle
  count over the hours using an assumed profile with two rush-hour peaks at 9am and 6pm. The
  profile is an assumption, not an observation, and the 13:00 to 15:00 slice used for the
  experiments sits in the flat trough between those assumed peaks.
- **Bengaluru covers 58 of 112 possible road-days** (16 roads × 7 days). Part of the
  skew between keys in the stream is therefore a coverage artifact of which road-days exist
  in the source, not a real difference in traffic between roads.
- **Bengaluru was run in one configuration**, not the reduced grid (two burst shapes, two
  magnitudes, one window length) listed in the project decisions. T5 compares the two datasets
  at the default configuration only, and Bengaluru `reweight` is unstable across seeds
  (T_acc 444 ± 250 s).

## Experiments not run

- **Tolerance sensitivity.** All results use tau = 5%. The 1% and 10% sensitivity runs listed
  in the project decisions were not run, so no result here says how T_acc moves with tau.
- **Window and slide.** Window length varies over 5, 10 and 30 minutes at a one-minute slide
  (a finer slide was tried for the shortfall analysis only).
- **Error metric scope.** Error is volume-weighted over the top-K keys (20 for NYC, 16 for
  Bengaluru), so keys outside the top K are not measured.

## Related mechanisms do not cover this case

The closest existing mechanisms are Flink's allowed lateness and result retraction (updating
an already-emitted window result). Both handle **late** events, which arrive after their
window has been emitted and can be folded back in. A **dropped** event never arrives, so neither
mechanism repairs the result. Recovering from shedding needs the dropped events to be
recoverable, which is what the replayable log provides in the repair strategy.
