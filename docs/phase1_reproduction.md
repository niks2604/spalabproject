# Phase I re-run (B1): do the numbers in CLAUDE.md still reproduce?

Re-run on 2026-12-17 with the code as committed (`0a6a8b1` + `c7ae671`):
`grid.py`, `run_blr.py`, `compare_recovery.py`. CLAUDE.md was **not** updated for the
mismatches below; it still states the old figures.

| CLAUDE.md claim | Re-run result | Status |
|---|---|---|
| NYC 2.87M events, Bengaluru 1.67M | 2,869,641 and 1,667,377 | matches |
| `grid_A/B/C.csv`, `grid_window.png` | byte-identical to the committed baseline | matches |
| T_acc = window length (5/10/30 min -> 300/600/1752 s) | 300 / 600 / 1752 (std 0 / 0 / 26.8 over 5 seeds) | matches; "exactly" is loose for 30 min (1752 +/- 27, not 1800) |
| T_acc invariant to shape and magnitude (with equal load) | 600 s in every shape x magnitude cell for `resume`, except step at 4x: 540 on one seed | matches with one exception (step 4x, one seed = 540) |
| ratio T_acc/T_perf = 19 to 24 for all shedding strategies | grid means: random 18.9, reweight 18.5, ratelimit 19.4, value 19.4. The 24 appears only for seed 42 alone (`compare_recovery.py`: 24.0) | **partly**: 5-seed range is 18.5-19.4; 24 is a single-seed value |
| backpressure: ratio 0.94, 5x worse latency | ratio 0.942; T_perf 127.4 s against about 26 s (4.9x) | matches (the "latency" is T_perf) |
| reweight cuts error magnitude 58-75%, never duration | peak error 0.084 against 0.197 (57%) on NYC; Bengaluru 0.056 against 0.221 (75%). T_acc 588 mean (one seed 540) | matches; the duration is unchanged on 4 of 5 seeds |
| repair: T_acc 600 -> 60 s | 60 s on every seed | matches |
| repair costs 464 worker-s | `compare_recovery.py` gives **65.1** worker-s (194 replayed events / 2.98 per s) | **does not match** |
| repair 3.7x more cost-efficient than rebuild | cost per second saved: repair 0.12, rebuild 1.16, a ratio of **9.7x** | **does not match** |
| Bengaluru reproduces T_acc 600, ratio 19 | `random`: T_acc 600, ratio 18.75 (reweight 540 / 16.9; backpressure 120 / 0.83) | matches |
| spike claim | corrected on request: see `docs/results.md` (spike section) | corrected |

## The recovery figure and the cost numbers

The committed `figures/sim_recovery.png` (written 2026-11-23 20:09) peaked at about 44%
error. Re-running `compare_recovery.py` today gives a peak of about 20%, consistent with
the `peak_err` of 0.203 the simulator now reports. The two figures come from different
versions of the simulator, and the 464 worker-seconds and the 3.7x in CLAUDE.md probably
come from the older one. Nothing in the repository records which version that was, so this
is an inference, not a finding: the current code cannot produce either number. The
regenerated figure replaces the old one in the working tree; the old one remains in git
history (`40b871f`).

Whichever numbers the report uses for repair cost must come from the current
`compare_recovery.py`: 65.1 worker-s for repair, 349.3 for rebuild, and a cost-efficiency
ratio of 9.7x, one seed (42), `random` shedding.
