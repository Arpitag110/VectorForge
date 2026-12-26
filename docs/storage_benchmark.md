# P03-T09 · Physical storage performance

**Start with 4,096 records per offline write batch.** For streaming numerical work, keep the existing 4,096-row default as a baseline and test smaller gathers, especially at 384 dimensions. The largest block consumed substantially more memory without a consistent throughput advantage.

These are measurements from Windows 11 build 26300 on an Intel Core i5-1334U (10 physical cores, 12 logical CPUs), 16.85 GB RAM, local C: NTFS, Python 3.13.7 and NumPy 2.5.5. The underlying drive model was not recorded. The timed experiment took 665.58 seconds of wall time including fixture setup, verification and warm-ups. The six required cases ran; the optional million-row case was omitted due to limited available memory. The benchmark process peaked at 708.76 MB of working set including inputs, reference objects, timings and mapped pages. See the separate memory experiment below for a cleaner estimate of reopening cost.

## Four-file storage

Median elapsed seconds per dataset including a final four-file sync. Speedup compares 4,096 with individual calls. File MB sums the four file lengths in decimal units.

| Rows | D | File MB | Individual s | 256 s | 4,096 s | Speedup | Records/s at 4,096 |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 1,000 | 128 | 0.957 | 0.485 | 0.153 | 0.133 | 3.63× | 7,499 |
| 10,000 | 128 | 9.590 | 11.129 | 1.410 | 1.324 | 8.41× | 7,553 |
| 100,000 | 128 | 96.106 | 61.708 | 7.970 | 6.941 | 8.89× | 14,407 |
| 1,000 | 384 | 1.981 | 0.913 | 0.099 | 0.094 | 9.75× | 10,684 |
| 10,000 | 384 | 19.830 | 7.761 | 0.862 | 0.793 | 9.79× | 12,618 |
| 100,000 | 384 | 198.506 | 69.461 | 8.273 | 7.760 | 8.95× | 12,887 |

At 100,000 records the synchronized bulk rates were 13.85 and 25.58 MB/s. The extra 102.4 MB at 384 dimensions comes entirely from the vector matrix. Both datasets used 31,610,869 payload bytes, 6,894,508 metadata bytes and 6,400,064 directory bytes including headers. The four headers add 256 bytes in total. Varying throughput across sizes and trial order makes linear extrapolation unreliable.

| 100k component time (seconds) | 128D individual | 128D bulk 4,096 | 384D individual | 384D bulk 4,096 |
|---|---:|---:|---:|---:|
| Vectors | 17.516 | 0.069 | 20.461 | 0.213 |
| Payloads | 11.038 | 0.296 | 12.339 | 0.347 |
| Metadata | 18.298 | 5.172 | 20.216 | 5.633 |
| Directory including location construction | 14.850 | 1.417 | 16.438 | 1.456 |
| Final synchronization | 0.008 | 0.071 | 0.007 | 0.124 |

Independently computed medians need not sum to the median total. Bulk numerical copies benefited most from amortizing individual calls. Strict JSON validation and serialization remain in the per-record metadata path. Profile these separately before optimizing, retaining byte limits and validation. Sync timings depend on dirty-page state and OS writeback. This experiment does not compare durability policies. For tighter staging budgets, 256 records achieved 87% and 94% of the larger batch's throughput at 100k.

![Write throughput and per-vector read latency](../benchmarks/results/storage/storage.png)

## Retrieval and startup

Per-call microseconds at 100k, reported as mean / median / P95 across the sampled operations in a trial, then median across trials.

| Path | 128D | 384D |
|---|---:|---:|
| ID lookup | 3.38 / 3.10 / 4.21 | 4.20 / 3.90 / 6.10 |
| UTF-8 chunk | 58.39 / 53.30 / 81.11 | 70.83 / 63.80 / 105.61 |
| Metadata | 88.92 / 77.10 / 116.20 | 112.37 / 94.00 / 147.74 |
| Full record | 236.70 / 216.25 / 366.08 | 298.43 / 267.25 / 464.97 |
| VectorStore sequential | 77.43 / 66.45 / 105.32 | 86.22 / 81.20 / 104.84 |
| MemoryMapper sequential | 71.03 / 65.60 / 82.11 | 83.60 / 79.40 / 97.94 |
| VectorStore random | 79.41 / 74.60 / 96.84 | 93.52 / 88.00 / 116.41 |
| MemoryMapper random | 81.95 / 73.50 / 105.50 | 89.37 / 84.50 / 110.33 |

Mapping was not consistently faster. For the 100k ordered index lists in groups of 4,096, VectorStore took 160 / 380 ms (320 / 404 MB/s), MemoryMapper 210 / 543 ms (244 / 283 MB/s) for 128D / 384D. The implementations use different copy strategies. Prefer contiguous access when row order allows. Compare real workloads before selecting a path solely for speed. Keep optional fields out of numerical scans and defer JSON parsing until needed.

| Rows | Directory rebuild ms, 128D / 384D | Mapping initialization ms, 128D / 384D |
|---:|---:|---:|
| 1,000 | 21.0 / 19.6 | 1.74 / 2.00 |
| 10,000 | 176.3 / 183.7 | 2.34 / 2.08 |
| 100,000 | 1,586.2 / 1,700.1 | 1.76 / 2.33 |

At 100k the three ordinary store opens took about 1.9–3.0 ms each. Reconstructing the directory dominates startup and grows with entry count. For Phase 4, reuse an opened directory and mapper for the lifetime of a compatible snapshot, validate identities and counts on open and explicitly close resources before replacement. Budget memory per open collection. No collection controller or publication policy was implemented.

## Block selection

100k active rows. Each pair lists 128D / 384D. Throughput in thousands of vectors/s includes ID resolution, visibility checks, numerical validation and copying. Peak traced MB includes the first returned block.

| Rows per block | Scan k/s | Gather k/s | Scan peak MB | Gather peak MB |
|---:|---:|---:|---:|---:|
| 256 | 352 / 209 | 236 / 178 | 0.17 / 0.50 | 0.28 / 0.80 |
| 1,024 | 354 / 196 | 267 / 146 | 0.70 / 2.01 | 1.09 / 3.19 |
| 4,096 | 372 / 197 | 236 / 148 | 2.81 / 8.05 | 4.33 / 12.72 |
| 8,192 | 373 / 197 | 222 / 149 | 5.63 / 16.12 | 8.66 / 25.44 |
| 16,384 | 320 / 201 | 227 / 151 | 11.28 / 32.25 | 17.32 / 50.88 |

![Block sweep and traced memory](../benchmarks/results/storage/blocks.png)

- For future exact scans start at 4,096 for 128D. It nearly matched 8,192 with half the traced peak. For 384D test 256 first, alongside 4,096 as the existing default.
- For scattered candidate retrieval the best observed 100k rates were at 1,024 for 128D and 256 for 384D. These full permutations may behave differently from short or locality-sorted IVF lists.
- For future IVF training start with 256–1,024 rows and budget separately for centroid and assignment arrays. Re-measure with actual arithmetic and representative cluster counts. No clustering, search or ranking was timed.

## Fresh-process memory

Median MB across three clean workers per configuration. The traced column comes from separate workers. RSS columns include the Python interpreter and imported libraries.

| Rows | D | Logical vectors | Directory traced retained | Directory RSS increase | RSS after reopen | Sampled scan peak RSS | Lifetime peak working set |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 1,000 | 128 | 0.512 | 0.284 | 0.233 | 38.55 | 39.85 | 39.85 |
| 10,000 | 128 | 5.12 | 2.745 | 3.777 | 42.00 | 48.82 | 50.93 |
| 100,000 | 128 | 51.2 | 32.080 | 35.103 | 73.26 | 126.31 | 128.41 |
| 1,000 | 384 | 1.536 | 0.284 | 0.291 | 38.74 | 42.12 | 42.12 |
| 10,000 | 384 | 15.36 | 2.745 | 3.736 | 41.98 | 61.14 | 69.01 |
| 100,000 | 384 | 153.6 | 32.080 | 34.562 | 72.73 | 230.57 | 238.44 |

At 100k, the directory retained about 321 traced bytes per record against 64 bytes per encoded entry. Mapping 51,200,064 or 153,600,064 bytes initially added a median 28,672 bytes to process RSS. During scans the OS brought pages into residency. A bounded block limits temporary arrays, but total working set can grow substantially. Preserve headroom for both resident mapped pages and the directory. The extra process probes were run separately from the timed matrix.

## Reproduce the experiment

From the repository root with the development and benchmark extras installed, choose a fresh output directory. The main run refuses to overwrite an existing directory. The separate memory probe creates its CSV exclusively. Use a writable Matplotlib cache directory.

```sh
python -B -m benchmarks.storage --output benchmarks/results/my_run
python -B -m benchmarks.storage_memory benchmarks/results/my_run
python -B -m benchmarks.storage_report benchmarks/results/my_run
```

The scripts run serially on one machine. No database, transaction manager or manifest is involved. All four storage files live in private temporary directories. Only measurements, source digests and charts are retained.

### What was timed

- The default matrix crosses 1,000, 10,000 and 100,000 records with 128 and 384 dimensions. Seed 42 drives NumPy standard normal Float32 arrays. IDs follow `7 × row + 11`. Each record includes a synthetic multilingual river survey chunk with one to seven repeated sentences and a nested JSON tag list. All fields are present. Compression, deletes and sparse visibility are outside this test.
- Each configuration warms up on 256 rows using the individual append path and all read paths. Three measured trials rotate the three batch sizes. Fresh files start with the same immutable headers. Generation, file creation, test-owned limits and verification stay outside operation timings. Individual calls use each store's single-record API. Bulk calls use contiguous slices and lists. The directory interval includes creating locations from actual append results. The complete interval includes these four stages and internal timing probes. It excludes outer loop bookkeeping, sample collection and handle closure.
- All writes use one final flush and fsync per file in vector, payload, metadata and directory order. The synced total is the sum of batch intervals plus this four-file barrier. No manifest is published. This is neither per-record durability nor atomic publication. Each body is read back in chunks and compared with an independently constructed SHA-256 reference. Physical sizes are file lengths including headers, without filesystem allocation rounding.
- The last verified file set in each rotation supplies the read workload. Time includes store construction and opening for each reopen operation. Directory opening includes header checks, entry decoding, validation and both dictionaries. Mapping initialization does not fault in the entire matrix. Reopen measurements are cache-warm. No direct I/O, cache eviction or physical disk bandwidth measurement was attempted.
- Sequential single-row reads use the first 1,000 rows. Random reads use the first 1,000 entries of a fixed permutation from seed 42 + N. Binary and mapped single-read order reverses on alternate trials. Both full-range paths use the same `read_rows(range(...))` API with up to 4,096 indices, including index validation. VectorStore coalesces contiguous runs. MemoryMapper gathers these indices. The dedicated contiguous mapping path is exercised through BlockReader. Random complete retrieval times ID resolution, ordinary vector read, UTF-8 decoding and JSON parsing. All retrieved values are checked outside the timers.
- Each block sweep scans all rows and gathers a complete shuffled permutation, with all rows active. The timer covers each iterator advance through return of an owned block. Every returned ID, position and vector is checked. Small datasets cap the effective block length. A separate first-block pass records peak traced allocation and output bytes, avoiding tracing overhead in the timed path. Larger output requests naturally cost more. Trace results exclude untracked native allocations and OS pages.
- Reopen RSS deltas in the timed process are sensitive to reused Python arenas. The supplemental run verifies the same body digests and starts two new Python processes per trial. One samples whole-process RSS through file opening, directory rebuild, mapping and a 4,096-row scan. The other traces directory construction only. Directory retained bytes include dictionaries, decoded locations, handle and context overhead. The sampled scan peak may miss transients. Windows peak working set covers process lifetime. Logical embedding bytes equal 4ND. The requested mapping span includes the aligned 64-byte header prefix. The OS may round virtual ranges and fault pages in or evict them independently of Python allocations.

### Reading the artifacts

[Environment and file sizes](../benchmarks/results/storage/environment.json) · [Per-trial data](../benchmarks/results/storage/trials.csv) · [Trial medians](../benchmarks/results/storage/summary.csv) · [Clean-process memory](../benchmarks/results/storage/memory.csv)

Each trial stores call count, record count, logical bytes, summed nanoseconds and per-call mean, median and P95. One call can be a whole batch or a single open. For single-call groups the three latency statistics coincide. A final short batch is included. The CSV retains trial statistics rather than every call timestamp. Summary fields are medians of the three corresponding trial statistics, including the within-trial P95s. They are not pooled percentiles. Speedup divides median baseline time by median comparison time for the same workload. Write baselines use individual calls, mapped reads use the corresponding binary path and block sweeps use 256 rows. MB/s uses decimal logical bytes, including all four bodies for writes and only actually requested content for reads. Lookup alone has no file throughput. Treat small differences cautiously given three trials, OS scheduling, timer overhead, fixed scan-before-gather order and evolving cache state.
