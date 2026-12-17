# Phase I re-run (B1): do the numbers in CLAUDE.md still reproduce?

Re-run on 2026-12-17 with the code as committed (`0a6a8b1` + `c7ae671`):
`grid.py`, `run_blr.py`, `compare_recovery.py`. CLAUDE.md was **not** updated for the
mismatches below; it still states the old figures.

| CLAUDE.md claim | Re-run result | Status |
|---|---|---|
| NYC 2.87M events, Bengaluru 1.67M | 2,869,641 and 1,667,377 | matches |
| `grid_A/B/C.csv`, `grid_window.png` | byte-identical to the committed baseline | matches |
| T_acc = window length (5/10/30 min -> 300/600/1752 s) | 300 / 600 / 1752 (std 0 / 0 / 26.8 over 5 seeds) | matches; CLAUDE.md reworded to "tracks"; the 30-minute shortfall is explained and tested in `docs/results.md` |
| T_acc invariant to shape and magnitude (with equal load) | 600 s in every shape x magnitude cell for `resume`, except step at 4x: 540 on one seed | matches with one exception (step 4x, one seed = 540) |
| ratio T_acc/T_perf = 19 to 24 for all shedding strategies | grid means: random 18.9, reweight 18.5, ratelimit 19.4, value 19.4. The 24 appears only for seed 42 alone (`compare_recovery.py`: 24.0) | **partly**: 5-seed range is 18.5-19.4; 24 is a single-seed value. CLAUDE.md corrected |
| backpressure: ratio 0.94, 5x worse latency | ratio 0.942; T_perf 127.4 s against about 26 s (4.9x) | matches (the "latency" is T_perf) |
| reweight cuts error magnitude 58-75%, never duration | peak error 0.084 against 0.197 (57%) on NYC; Bengaluru 0.056 against 0.221 (75%). T_acc 588 mean (one seed 540) | matches; the duration is unchanged on 4 of 5 seeds |
| repair: T_acc 600 -> 60 s | 60 s on every seed | matches |
| repair costs 464 worker-s | `compare_recovery.py` gives **65.1** worker-s (194 replayed events / 2.98 per s) | **does not match today's default slice**; reproduces under the original configuration (460.6 worker-s). CLAUDE.md states the current-default figure, 65.1 |
| repair 3.7x more cost-efficient than rebuild | cost per second saved: repair 0.12, rebuild 1.16, a ratio of **9.7x** | **does not match today's default slice**; reproduces under the original configuration (3.8x). CLAUDE.md states the current-default figure, 9.7x |
| Bengaluru reproduces T_acc 600, ratio 19 | `random`: T_acc 600, ratio 18.75 (reweight 540 / 16.9; backpressure 120 / 0.83) | matches |
| spike claim | corrected on request: see `docs/results.md` (spike section) | corrected |

## The recovery figure and the cost numbers (settled)

The committed `figures/sim_recovery.png` (written 2026-11-23 20:09) peaked at about 44%
error, and the old CLAUDE.md said 464 worker-seconds and 3.7x. Today's `compare_recovery.py`
gives a peak of about 20%, 65.1 worker-seconds and 9.7x. **The difference is the
configuration, not a change in the simulator's logic.** The original run used:

- `start = None`, which loads from the first event (2024-01-01 00:00): 13,790 events,
  capacity 2.16/s. Today's default slice (2024-01-15 10:00) has 8,690 events and
  capacity 2.98/s.
- `capacity_mult = 1.5` and `bucket_s = 5`.

The original run's header read `events=13790  capacity=2.16/s  bucket=5s`. Re-running that
configuration with the current simulator (`python src/analysis/old_config_check.py`, one
seed, `random` shedding, 10-minute window; rows in `results/old_config_repair_cost.csv`):

| | old figures | original configuration, rerun now | today's default |
|---|---|---|---|
| events / capacity | 13,790 / 2.16 per s | 13,790 / 2.16 per s | 8,690 / 2.98 per s |
| peak error | 0.438 | 0.436 | 0.203 |
| dropped | about 1,002 | 995 | 194 |
| repair worker-s | 464 | 460.6 | 65.1 |
| rebuild / repair efficiency | 3.7x | 3.8x | 9.7x |

The rerun matches the old figures to within about 1% on peak error, drops and
worker-seconds, and 3.8x against 3.7x on the ratio. The small residual is consistent with
minor code differences since the original run; it does not change any conclusion. The
header, which matches exactly, identifies the configuration.

An earlier version of this note attributed the old figures to `capacity_mult = 1.5` alone
and said the attribution was unconfirmed. Checked against today's default slice, 1.5 gives
0.372 / 518 drops / 347.7 worker-s / 3.6x, which does not match. The slice was the missing
variable.

**Which numbers the report uses.** Repair cost depends strongly on how overloaded the
system is: at capacity 2.16/s the repair efficiency advantage over rebuild is 3.8x, at
2.98/s it is 9.7x. CLAUDE.md states the current-default figures (65.1 worker-s, 9.7x). The
report should either state the configuration beside each figure or report both.
