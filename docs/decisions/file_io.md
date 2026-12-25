# P02-T05 · BinaryFile I/O measurements

[Raw passes](../../benchmarks/results/file_io/20261225T095957779664Z/raw.csv) · [Summary](../../benchmarks/results/file_io/20261225T095957779664Z/summary.csv) · [Run manifest](../../benchmarks/results/file_io/20261225T095957779664Z/run_manifest.json)

On this Windows 11 NTFS volume, grouping adjacent records reduced application-level I/O overhead at every tested size and width. **Start with 1,000 rows per sequential transfer and evaluate 4,096 for long contiguous runs.** Keep the existing configurable 4,096-row limit. For wider embedding reads, include 100-row blocks in tuning. No production default changed.

The run on 25 December 2026 used a 13th Gen Intel Core i5-1334U, 15.69 GiB RAM, Python 3.13.7, NumPy 2.5.5, psutil 7.2.2 and Matplotlib 3.11.2. Elapsed wall time was about 8 min 14 s including verification and plotting. All 468 passes across 156 cases verified exactly. Independently checked byte counts, call counts, script fingerprint, summary medians and five PNG files. Timed logical transfers totaled 13,330,944,000 bytes. Highest observed post-pass RSS was 330.61 MiB. This includes the harness, especially the full input and output buffers.

## Sequential and random transfers

Median MB/s at 100,000 records, with no timed synchronization. Each cell measures the same logical byte count within a row. The final column compares the 4,096-record median with the individual baseline.

| Bytes | Operation | 1 | 100 | 1,000 | 4,096 | Speedup |
|---:|---|---:|---:|---:|---:|---:|
| 64 | write | 0.71 | 63.93 | 316.31 | 691.95 | 972.4× |
| 64 | read | 0.79 | 66.39 | 344.96 | 599.38 | 756.3× |
| 64 | append | 0.73 | 48.71 | 256.66 | 623.50 | 858.2× |
| 512 | write | 5.69 | 347.36 | 762.85 | 802.05 | 141.0× |
| 512 | read | 6.20 | 314.45 | 274.49 | 362.75 | 58.5× |
| 512 | append | 5.59 | 272.86 | 847.75 | 829.82 | 148.4× |
| 1536 | write | 16.94 | 541.05 | 2087.88 | 937.74 | 55.3× |
| 1536 | read | 18.17 | 547.32 | 377.85 | 444.27 | 24.4× |
| 1536 | append | 76.51 | 821.18 | 808.70 | 1170.14 | 15.3× |

For 64-byte reads, 4,096 records per transfer reduced 100,000 calls to 25. One call averaged 427 µs across the median pass, versus 80.75 µs for a single record. Total scan time fell from 8,075 ms to 10.68 ms. The gains include avoiding repeated Python calls, file size checks and seeks. They do not measure disk speedup.

| Bytes | Sequential single-record ms | Random single-record ms | Random / sequential |
|---:|---:|---:|---:|
| 64 | 8075.19 | 9516.44 | 1.18× |
| 512 | 8255.02 | 9981.51 | 1.21× |
| 1536 | 8451.62 | 9657.05 | 1.14× |

![Read order](../../benchmarks/results/file_io/20261225T095957779664Z/random_read.png)

### Batch size with lowest observed median per dataset

| Records | Width | Overwrite | Read | Append |
|---:|---:|---:|---:|---:|
| 1000 | 64 | 1000 | 1000 | 1000 |
| 1000 | 512 | 1000 | 1000 | 1000 |
| 1000 | 1536 | 1000 | 100 | 1000 |
| 10000 | 64 | 4096 | 4096 | 1000 |
| 10000 | 512 | 4096 | 100 | 4096 |
| 10000 | 1536 | 4096 | 100 | 4096 |
| 100000 | 64 | 4096 | 4096 | 4096 |
| 100000 | 512 | 4096 | 4096 | 1000 |
| 100000 | 1536 | 1000 | 100 | 4096 |

All widths benefited from batching. Individual trials varied substantially. For 100,000 × 1,536 bytes, the 1,000-row overwrite range was 48.28–184.40 ms versus 68.05–164.71 ms for 4,096. The 100-row read range was 78.77–346.61 ms versus 201.21–428.04 ms for 4,096. Single-record appends ranged from 1,989 to 10,383 ms. Repeat under controlled load on the deployment filesystem before choosing a fixed batch size.

![Overwrites](../../benchmarks/results/file_io/20261225T095957779664Z/write.png)
![Sequential reads](../../benchmarks/results/file_io/20261225T095957779664Z/read.png)
![Appends](../../benchmarks/results/file_io/20261225T095957779664Z/append.png)

## Synchronization cost

Append 100,000 records in 1,000 calls of 100 records. Median pass times in ms. Intervals count records. End means one timed request. Only compare throughput within the same durability requirement.

| Width | No timed sync | Flush 100 | Flush 1,000 | Flush end | Fsync 100 | Fsync 1,000 | Fsync end |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 64 | 131.38 | 125.77 | 133.01 | 120.73 | 1609.37 | 281.79 | 138.75 |
| 512 | 187.64 | 184.34 | 201.89 | 170.74 | 1690.25 | 364.34 | 215.16 |
| 1536 | 187.05 | 334.99 | 76.08 | 297.92 | 1736.37 | 543.58 | 429.09 |

At 512 bytes, 1,000 sync requests took a median 1,690 ms for the pass, 100 requests took 364 ms and one took 215 ms. The 100-request trials ranged from 268 to 2,501 ms. Differences between flush-only and unsynchronized cases can reflect system noise. Neither gives an OS durability barrier during timing.

![Synchronization interval](../../benchmarks/results/file_io/20261225T095957779664Z/sync.png)

## Recommendations for Phase 3 planning

1. Pack contiguous directory entries into bounded blocks. A 4,096-entry block uses 256 KiB. For 512- and 1,536-byte rows, that block size needs 2 MiB and 6 MiB respectively before temporary copies. Set both row and byte budgets for variable-length content.
2. Keep individual reads for sparse requests. Consider grouping adjacent offsets when possible and restoring request order. Measure that strategy separately since the randomized workload here used single-record calls only.
3. Separate batching from durability. Allow the future coordinator to group writes within a commit and synchronize every affected file before publication. Never defer a required sync beyond acknowledgement for speed.
4. Verify complete ranges and exact byte counts. Revisit buffer copies and tail latency with real workload distributions. No collection, transaction, search or recovery performance was measured.

## Reproduce the run

From the repository root in an activated Python 3.12+ environment, run the following commands. The default matrix writes temporary files on the system temp volume. Use `--temp-root` to choose a different existing scratch directory. Every run gets a new timestamped output directory.

```powershell
python -m pip install -e ".[dev,benchmark]"
python -B -m benchmarks.file_io
```

The [script](../../benchmarks/file_io.py) calls the actual BinaryFile methods. Seed 42 drives deterministic case ordering. For each width, Random(42 + width) produces a byte stream shared by all workloads. Random(42 + record count) generates one permutation used across widths and repeats. See the [manifest](../../benchmarks/results/file_io/20261225T095957779664Z/run_manifest.json) for the machine, versions and fingerprints. The bytes represent record widths only. They do not encode directory fields or simulate scoring.

- Each width starts with one untimed pass for each 100-row case. Three measured repetitions per case run serially in shuffled order within each dataset. Batches larger than the dataset are omitted. The last transfer may be short.
- The timed region includes loop and slicing overhead, BinaryFile size checks, seeks, data transfer and any requested flush or sync. Writes overwrite prefilled inverted bytes. Appends grow a new empty file and check each returned offset. Reads fill an already allocated buffer at the corresponding positions, so random reads also scatter in memory. Sequential and random single-record reads visit every row once.
- Source generation, file creation, initial population and sync, exact equality checks, final untimed draining and removal are outside the timer. Writes and appends are reopened and compared in 1 MiB pieces. Read buffers start with inverted bytes so missing transfers fail verification. Verification uses the OS cache and cannot demonstrate survival after power loss.
- Raw time is in nanoseconds. Average latency divides each pass time by transfer calls and includes policy overhead. Logical calls count data methods plus explicit synchronization methods once each. An fsync call includes a flush. Internal seeks, metadata checks, setup and verification do not count as extra logical calls. MB/s uses 1,000,000 bytes per MB. Summary rates use median elapsed time. Speedup divides the same operation's single-record median by the batched median under the same policy.
- RSS readings bracket the pass and include Python, source bytes, order and any read buffer. They exclude transient peaks and cannot isolate the operating system cache. Working memory in this harness scales with the input. This is different from the bounded buffers recommended for production.
- All trials share one process. Clock changes, background activity, allocator reuse, filesystem caching and device write-back can affect measurements. There was no cache eviction or direct disk I/O. Three passes give descriptive ranges, not reliable tail percentiles. The hardware medium, controller cache and actual physical bytes transferred were not measured.

## Durability boundaries

The batch sweep requests no synchronization within the timer. BinaryFile wraps unbuffered FileIO, so flush alone adds no file durability guarantee. A timed flush_and_sync requests OS file synchronization through os.fsync. Shorter intervals reduce the number of records since the last completed request at the cost of more barriers. The end-only mode requests one barrier after all appends. The final incomplete group also receives a barrier. A deferred sync after timing drains other write cases for verification. File synchronization alone provides no atomic multi-file commit, directory synchronization or crash-recovery guarantee.
