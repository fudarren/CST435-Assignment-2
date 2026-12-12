# Performance evaluation: Hadoop WordCount

## Methodology and environment

The experiment evaluated strong scaling in Hadoop Streaming 3.5.0. The input
was a fixed synthetic Zipf corpus (seed 435), split into eight text files
totaling 104,857,635 bytes (100 MiB). Each file fits in one HDFS block, giving
eight map input splits. The Python mapper tokenizes the input, the combiner
aggregates partial counts, and Hadoop shuffles and sorts the keys before two
reducers produce the final word counts. The same image, dataset and reducer
count were used at each worker count.

The deployment ran on Windows 11 with an Intel Core i5-10300H (four physical
cores, eight logical processors) and 23.8 GiB of RAM. Docker Desktop 4.102.0
used Linux containers through WSL 2; its engine reported eight logical CPUs
and 11.58 GiB of memory. Each worker hosted a DataNode and a NodeManager.
YARN advertised 1,536 MiB and two vcores per worker, with 512 MiB requested
by each map task, reduce task and application master. These are scheduler
resources, not dedicated CPU cores or per-container Docker limits.

The configurations used one master plus 1, 2 or 4 workers (2, 3 or 5 Docker
containers total, respectively). The harness recreated the cluster for each
configuration, verified the required YARN nodes and live HDFS DataNodes, and
ran one warm-up before five measured repetitions. The warm-up populated HDFS;
measured repetitions reused that input without an explicit cache flush.
A monotonic wall-clock timer covered Hadoop job submission to completion,
including scheduling, mapping, shuffle and reduction. It excluded Docker
startup, input staging, output download and validation. Every job's output
was checked against an independent single-process `collections.Counter`
reference; only successful, validated measured runs entered the analysis.

## Metrics

For each configuration, report the mean, median, minimum, maximum and sample
standard deviation. With mean wall time \(T_p\) at \(p\) workers, speedup is
\(T_1/T_p\), parallel efficiency is \(100(T_1/T_p)/p\), and time reduction is
\(100(T_1-T_p)/T_1\).

## Experimental results

The initial series completed the one-worker runs but hit a readiness probe
timeout while starting the two-worker configuration. Those observations
remain in `results/raw/medium-strong-scaling.jsonl`. After correcting the
readiness retry and explicitly tearing down each configuration, the series
resumed at two and four workers. The image ID changed on rebuild, so a new
one-worker baseline used the same saved image as the resumed series. Only
`medium-strong-scaling-baseline.jsonl` and `medium-strong-scaling-resume.jsonl`
are inputs to the final comparison.

All 15 measured runs and all three warm-ups passed exact output validation
(17,960,671 total tokens; 49,984 distinct words). Warm-ups were not included
in the table. The image ID and the eight input SHA-256 values matched across
the two final logs.

| Workers | Valid runs | Mean (s) | Median (s) | Sample SD (s) | Min–max (s) | Speedup | Efficiency (%) | Time reduction (%) |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 5 | 100.49 | 97.67 | 9.66 | 88.37–114.03 | 1.000 | 100.00 | 0.00 |
| 2 | 5 | 96.05 | 95.34 | 6.43 | 88.77–105.65 | 1.046 | 52.32 | 4.43 |
| 4 | 5 | 95.79 | 99.37 | 15.20 | 75.82–115.28 | 1.049 | 26.23 | 4.68 |

Figures: [mean time with sample SD](../results/graphs/medium_execution_time.svg),
[measured and ideal speedup](../results/graphs/medium_speedup.svg), and
[parallel efficiency](../results/graphs/medium_efficiency.svg). Each is also
available as a 300 DPI PNG under `results/graphs/`.

## Scalability analysis

The mean fell by 4.45 s from one to two workers, but adding two more workers
reduced it by just 0.26 s. Four workers achieved 1.049× speedup, well short of
the ideal 4×, while efficiency fell from 52.32% at two workers to 26.23% at
four. The four-worker median was higher than both other medians, and the
four-worker sample standard deviation was the largest. All three observed
ranges overlap. These five samples per configuration show a small reduction
in the means but do not establish a reliable speed advantage from adding
workers for this workload.

## Limitations

This design compares worker-container counts on one physical host, not one
total container against multiple containers or scaling across multiple cloud
machines. The fixed master remains present in the baseline. The single host
shares CPU, memory, storage and virtual networking across all containers.
The eight map tasks offer data parallelism, but only two reduction tasks
can run concurrently. Scheduling, application startup and shuffle overhead
are plausible contributors to non-linear scaling; wall times alone do not
isolate them or estimate the serial fraction in Amdahl's Law reliably.
The final configurations ran in the fixed order 2, 4, then 1, rather than in
randomized blocks; changing host load, thermal state, or caching over time
may therefore confound comparisons. This single dataset does not establish
how scaling changes with workload size.

## Conclusion

For this 100 MiB workload on one Windows/WSL 2 host, adding workers gave little
mean speedup and did not justify four workers on performance evidence alone.
A follow-up should rotate the configuration order and collect task locality,
map/reduce phase durations, shuffle bytes, and per-run host resource metrics
before assigning a cause to the limited scaling.
