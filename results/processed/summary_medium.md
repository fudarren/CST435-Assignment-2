# WordCount performance summary: medium

| Workers | Valid runs | Failed/invalid | Mean (s) | Median (s) | Sample SD (s) | Min (s) | Max (s) | Speedup | Efficiency (%) | Time reduction (%) |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 5 | 0 | 100.4932 | 97.6738 | 9.6572 | 88.3709 | 114.0299 | 1.0000 | 100.0000 | 0.0000 |
| 2 | 5 | 0 | 96.0451 | 95.3404 | 6.4300 | 88.7662 | 105.6501 | 1.0463 | 52.3157 | 4.4263 |
| 4 | 5 | 0 | 95.7891 | 99.3687 | 15.2026 | 75.8188 | 115.2838 | 1.0491 | 26.2277 | 4.6810 |

Only successful measured runs whose Hadoop output passed validation are included. Standard deviation is the sample standard deviation and is blank when fewer than two valid measurements exist. Missing or invalid observations remain in the raw log and are excluded from these statistics.
