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