# WordCount performance summary: medium

| Workers | Valid runs | Failed/invalid | Mean (s) | Median (s) | Sample SD (s) | Min (s) | Max (s) | Speedup | Efficiency (%) | Time reduction (%) |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 5 | 0 | 144.2191 | 143.8504 | 0.6741 | 143.6557 | 145.2127 | 1.0000 | 100.0000 | 0.0000 |
| 2 | 5 | 0 | 87.5925 | 87.6470 | 0.5087 | 86.8895 | 88.2762 | 1.6465 | 82.3239 | 39.2643 |
| 3 | 5 | 0 | 71.7727 | 67.8576 | 9.3163 | 65.6596 | 88.2303 | 2.0094 | 66.9795 | 50.2335 |

Only successful measured runs whose Hadoop output passed validation are included. Standard deviation is the sample standard deviation and is blank when fewer than two valid measurements exist. Missing or invalid observations remain in the raw log and are excluded from these statistics.
