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
| repair costs 464 worker-s | `compare_recovery.py` gives **65.1** worker-s (194 replayed events / 2.98 per s) | **does not match**. CLAUDE.md corrected to 65.1 |
| repair 3.7x more cost-efficient than rebuild | cost per second saved: repair 0.12, rebuild 1.16, a ratio of **9.7x** | **does not match**. CLAUDE.md corrected to 9.7x |
| Bengaluru reproduces T_acc 600, ratio 19 | `random`: T_acc 600, ratio 18.75 (reweight 540 / 16.9; backpressure 120 / 0.83) | matches |
| spike claim | corrected on request: see `docs/results.md` (spike section) | corrected |

## The recovery figure and the cost numbers

The committed `figures/sim_recovery.png` (written 2026-11-23 20:09) peaked at about 44%
error. Re-running `compare_recovery.py` today gives a peak of about 20%, consistent with
the `peak_err` of 0.203 the simulator now reports. The old figure, and the 464
worker-seconds and 3.7x in the old CLAUDE.md, come from a lower-capacity configuration
that the current code does not reproduce. The project owner's recollection is
`capacity_mult = 1.5` with `peak_err` 0.438 and about 1,002 drops. **That attribution is
unconfirmed.** Checked on 2026-12-17 against the current simulator (seed 42, `random`
shedding, 10-minute window, default 5 s bucket):

| configuration | peak error | dropped | repair worker-s | rebuild / repair efficiency |
|---|---|---|---|---|
| old figures (recollected) | 0.438 | about 1,002 | 464 | 3.7x |
| `capacity_mult` 1.5 | 0.372 | 518 | 347.7 | 3.6x |
| `capacity_mult` 3.0 (default, used now) | 0.203 | 194 | 65.1 | 9.7x |

The efficiency ratio at 1.5 is close to the old one, and nothing else is. A search over
`capacity_mult` from 1.0 to 2.5 and `bucket_s` from 0 to 5 found no configuration giving
the old peak error, drop count and worker-seconds together. 464 worker-seconds from about
1,002 drops would imply a capacity near 2.2 events/s, which is `capacity_mult` of about 2.2,
not 1.5. So the older figures came from an earlier simulator version or a configuration
that is not recorded in the repository. The current numbers (65.1 worker-s, 9.7x, from the
current `compare_recovery.py`, one seed) are the ones the report uses.
