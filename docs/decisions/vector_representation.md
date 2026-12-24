# Vector representation decision

[Run manifest](../../benchmarks/results/vector_representation/20261224T150109678070Z/run_manifest.json) · [Full summary](../../benchmarks/results/vector_representation/20261224T150109678070Z/summary.csv) · [Figures](../../benchmarks/results/vector_representation/20261224T150109678070Z/plots)

## Decision

Retain contiguous NumPy Float32 for primary embeddings. At 100,000 × 128 it used 48.83 MiB of numerical storage and added 48.84 MiB to the median working set. Float64 added 97.66 MiB and lists added 497.90 MiB. Float32 therefore saved about 50% versus Float64 and 90% versus lists in this run. Each vector occupies 512 packed bytes. The memory advantage held at every size.

Python lists accept ordinary Python values and had the fastest matched full scalar traversal at 100,000 rows (2,309 ms sequential versus 3,701 ms for Float64 and 4,243 ms for Float32). Their boxed values avoid NumPy scalar conversion in the loop. They also preserved every source value. The costs were 396.73 MiB of logical allocation, slower construction and much slower native scans at that size.

Float64 preserved every source bit for these finite nonzero inputs. It had the lowest median sequential native scan time at 100,000 rows (27.84 ms versus 44.64 ms for Float32), and the fastest creation at 1,000 rows. Copying a Float64 source needs no conversion. Keep Float64 available for precision-sensitive arithmetic and as a reference.

Float32 creation took 61.00 ms versus 106.32 ms for Float64 at 100,000 rows. Its random native pass took 128.11 ms versus 178.46 ms for Float64. Its scan accumulates in Float64, so it also pays for widening. All 12.8 million components changed on conversion, with relative reconstruction error 2.536 × 10⁻⁸. This is small for these inputs but cannot establish that close rankings are preserved.

**Timing uncertainty matters.** At 100,000 rows Float64 sequential native trials ranged from 7.23 to 44.67 ms (68% coefficient of variation). Random native trials ranged from 48.51 to 209.22 ms (53%), overlapping the Float32 range of 107.12 to 145.97 ms. Trials for each representation ran together in one worker, so changing system conditions could bias comparisons. The recommendation rests primarily on memory and measured representation error. Repeat under controlled load before generalizing speed comparisons.

Measured on Windows 11, Intel Core i5-1334U (10 physical cores, 12 logical processors), 15.69 GiB RAM, Python 3.13.7 and NumPy 2.5.5. The controller requested one thread per numerical library.

## Memory and creation

| Vectors | Representation | Raw MiB | Owned MiB | RSS Δ MiB | Peak Δ MiB | Create ms |
|---:|---|---:|---:|---:|---:|---:|
| 1000 | python_list | 0.977 | 3.967 | 4.910 | 4.910 | 6.619 |
| 1000 | numpy_float64 | 0.977 | 0.977 | 0.980 | 0.980 | 0.188 |
| 1000 | numpy_float32 | 0.488 | 0.488 | 0.496 | 0.496 | 0.542 |
| 10000 | python_list | 9.766 | 39.673 | 49.785 | 49.785 | 89.107 |
| 10000 | numpy_float64 | 9.766 | 9.766 | 9.773 | 9.773 | 7.526 |
| 10000 | numpy_float32 | 4.883 | 4.883 | 4.895 | 4.895 | 1.897 |
| 100000 | python_list | 97.656 | 396.729 | 497.898 | 497.898 | 831.588 |
| 100000 | numpy_float64 | 97.656 | 97.656 | 97.664 | 97.664 | 106.321 |
| 100000 | numpy_float32 | 48.828 | 48.828 | 48.840 | 48.840 | 60.996 |

Raw bytes for lists express the equivalent packed double values. Owned bytes include list slots, row containers and one boxed Python float per component, or the owning NumPy array including its buffer. RSS is the Windows working set. Each delta subtracts the median of five preconstruction readings with the reference and permutation live from the median of five postconstruction readings. The peak column uses the highest controller or postconstruction sample minus the same baseline. The table reports medians across five fresh workers. A nominal 5 ms poll can miss brief peaks. Allocator reuse, page granularity and working-set changes affect RSS, especially for small arrays.

Creation is the median of ten materializations from a resident Float64 source after two warm-ups. Float64 makes a real copy, Float32 casts, and lists use tolist. This excludes source generation, cleanup, checks and process startup. Each size and kind has one timing worker, so repetitions share allocator state.

## Access time in milliseconds per dataset pass

| Vectors | Representation | Seq component | Rand component | Seq scalar | Rand scalar | Seq native | Rand native |
|---:|---|---:|---:|---:|---:|---:|---:|
| 1000 | python_list | 0.280 | 0.348 | 24.579 | 24.404 | 3.826 | 4.356 |
| 1000 | numpy_float64 | 0.855 | 0.979 | 47.210 | 47.730 | 0.170 | 0.485 |
| 1000 | numpy_float32 | 0.826 | 0.898 | 47.484 | 46.706 | 0.465 | 0.622 |
| 10000 | python_list | 4.606 | 10.614 | 236.735 | 252.672 | 38.479 | 51.436 |
| 10000 | numpy_float64 | 9.356 | 10.276 | 451.986 | 429.424 | 4.467 | 13.265 |
| 10000 | numpy_float32 | 2.101 | 2.735 | 109.664 | 119.546 | 0.899 | 2.860 |
| 100000 | python_list | 47.826 | 144.994 | 2308.837 | 2581.281 | 362.825 | 554.990 |
| 100000 | numpy_float64 | 26.847 | 39.829 | 3701.224 | 3932.004 | 27.844 | 178.457 |
| 100000 | numpy_float32 | 80.144 | 105.871 | 4242.937 | 4336.037 | 44.642 | 128.110 |

Component reads the first value of each row. Scalar visits all 128 values through Python iteration. Both convert values to Python floats. Native uses row sums for lists and NumPy reductions with Float64 accumulation for arrays. Random native includes gathering up to 4,096 rows at a time. The random permutation visits each row once. Block gathering and locality both contribute to the difference from sequential scans. The benchmark measures warmed in-memory operations. A warmed run does not imply all values fit in the CPU cache.

## Reconstruction against the Float64 source

| Vectors | Representation | MAE | RMSE | Max error |
|---:|---|---:|---:|---:|
| 1000 | python_list | 0.000 | 0.000 | 0.000 |
| 1000 | numpy_float64 | 0.000 | 0.000 | 0.000 |
| 1000 | numpy_float32 | 1.720e-8 | 2.548e-8 | 2.313e-7 |
| 10000 | python_list | 0.000 | 0.000 | 0.000 |
| 10000 | numpy_float64 | 0.000 | 0.000 | 0.000 |
| 10000 | numpy_float32 | 1.716e-8 | 2.537e-8 | 2.359e-7 |
| 100000 | python_list | 0.000 | 0.000 | 0.000 |
| 100000 | numpy_float64 | 0.000 | 0.000 | 0.000 |
| 100000 | numpy_float32 | 1.716e-8 | 2.535e-8 | 2.382e-7 |

The precision analysis compares reconstructed components in Float64 and excludes zero denominators from relative errors. The [precision export](../../benchmarks/results/vector_representation/20261224T150109678070Z/precision.csv) includes relative errors and counts. A rounded component can differ by very little. No similarity score, ranking or recall was measured.

## Reproduction

From the repository root with Python 3.12+ in an active environment, install the benchmark and testing extras and run the default matrix.

```powershell
python -m pip install -e ".[dev,benchmark]"
python -B -m benchmarks.vector_representation
python -B -m pytest -q
```

The manifest records versions, script digest, hardware, worker thread settings and dataset fingerprints. For matching inputs use the recorded NumPy version. PCG64 seeds 42 and 12345 generate standard normal data and access orders. Seed 2026 schedules workers and drives workload shuffling with the dataset size added. Timing samples share one permutation within each size. The raw CSV records elapsed nanoseconds across all passes. Divide by the passes column before aggregating. Min–max whiskers show observed variability. Ten trials provide a descriptive p95 only. Hardware load, clock speed and cache residency were uncontrolled. Results apply to this machine and synthetic distribution.
