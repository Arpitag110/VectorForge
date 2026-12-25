# Phase 2 completion report — Binary Storage Foundation

**Technical gate passed on 25 December 2026.** This review covers main at `e6f52b6`. The five tasks provide exact file I/O, two fixed-width codecs, failure tests and measured I/O evidence. [Phase 1](phase_1_completion.md) supplies the logical models and domain exceptions. Collection storage, lookup, deletion and recovery are still unimplemented.

## Architecture and interface review

| Task and commit | Responsibility and verified contract |
|---|---|
| [T01 BinaryFile](../vectorforge/storage/binary_file.py) · `90c706a` | Exclusive create, nontruncating open with writable opt-in, size, read_exact, write_all, append returning the starting offset, truncate, flush, flush_and_sync, close, closed and context management. |
| [T02 FileHeaderCodec](../vectorforge/storage/file_header.py) · `a3bbd9d` | FileKind identifies the role. Frozen FileHeader carries identity. encode and decode handle bytes, validate compares expected identity, write_new requires an empty file and read checks the prefix against the caller's trusted identity. |
| [T03 RecordCodec](../vectorforge/storage/record_codec.py) · `5718cb5` | encode_directory and decode_directory translate one RecordLocation. RecordFlags describes field presence. directory_offset checks the complete entry range before computing its file position. |
| [T04 corruption tests](../tests/test_binary_corruption.py) · `6d39a00` | Independent directory images, single-field changes, every missing suffix of a required second entry, permission errors, interrupted transfers, partial disk-full writes and unchanged bytes after rejected reads. |
| [T05 I/O benchmark](../benchmarks/file_io.py) · `e6f52b6` | Runs BinaryFile against private scratch files and verifies data outside timed regions. Separates transfer batching from synchronization frequency. |

Dependencies flow from the header codec to BinaryFile and from the entry codec to the header size and core RecordLocation. BinaryFile depends on standard-library I/O and existing domain exceptions. It has no schema or index dependency. Production storage imports no benchmark libraries. Public APIs use type hints and docstrings. Structural checks are shared between encoding and decoding. Source review and regression testing revealed no production defect requiring correction. No static type-checking or exhaustive fault proof is claimed.

BinaryFile uses unbuffered FileIO. Reads use bounded requests but return the complete requested bytes. Writes use memoryviews, reject gaps and allow extension from EOF. Explicit truncate handles resizing. Short transfers advance only by completed bytes. Interrupted transfers retry, zero-progress writes fail and interrupted close is surfaced to avoid reusing a descriptor. The caller serializes access. A partial write can leave a prefix.

Bad caller parameters raise ValidationError. Missing files, permissions and ordinary OS failures raise StorageError with their underlying cause. Missing required bytes, malformed structures and identity mismatches raise CorruptStorageError. An unknown header version raises UnsupportedFormatError. A read failure never authorizes resetting an existing file.

## Verified v1 layouts

Offsets are zero-based bytes. Both struct sizes and both public codec constants were checked against 64. The independent tests check literal byte sequences against [DESIGN.md §§5.2–5.5](../DESIGN.md). The leading `<` selects little-endian standard sizes without native padding.

### File header · `<8sHHIIIQ16s16s`

| Offset | Bytes | Field | Rule |
|---:|---:|---|---|
| 0 | 8 | Magic | ASCII VFORGE followed by two NULs |
| 8 | 2 | Version | uint16, 1 |
| 10 | 2 | File kind | uint16, identifiers below |
| 12 | 4 | Header size | uint32, 64 |
| 16 | 4 | Dimensions | uint32, positive for vectors and centroids, zero otherwise |
| 20 | 4 | Element size | uint32, bytes per element |
| 24 | 8 | Generation | uint64, storage or index generation |
| 32 | 16 | Collection UUID | Canonical RFC byte sequence, UUID.bytes |
| 48 | 16 | Reserved | All zero |

Kind IDs and widths are vectors (1, 4), payloads (2, 1), metadata (3, 1), directory (4, 64), centroids (5, 4), cluster offsets (6, 8) and cluster members (7, 8). Decode verifies internal consistency. Reading also compares kind, UUID, dimensions and generation. The codec prevents reinitializing a nonempty file. The raw file owner must prevent later overwrites. Committed lengths and counts belong outside the header.

### Directory entry · `<QQQQQQI12s`

| Offset | Bytes | Field |
|---:|---:|---|
| 0 | 8 | Public vector ID, uint64 |
| 8 | 8 | Physical vector row, uint64 |
| 16 | 8 | Payload offset, uint64 |
| 24 | 8 | Payload length, uint64 |
| 32 | 8 | Metadata offset, uint64 |
| 40 | 8 | Metadata length, uint64 |
| 48 | 4 | Flags, uint32 |
| 52 | 12 | Reserved, all zero |

Entry i starts at `64 + 64*i`. Both endpoints must fit BinaryFile's signed 64-bit positioning limit. Encoded variable spans use checked uint64 arithmetic. Actual file and committed bounds still require external context.

- Bit 1 signals text and bit 2 signals metadata. No other live bits are defined. An absent field has zero offset and length. A present span starts at byte 64 or later. Empty text retains its flag and append position. The smallest JSON object takes two UTF-8 bytes.
- Bit 0 alone marks a tombstone with row UINT64_MAX and both spans zero. The codecs reject tombstones by default. Explicit format inspection does not enable deletion. The sentinel is invalid on live entries.

## Regression evidence and gate

From the repository root with both optional extras installed on Windows 11, Python 3.13.7, NumPy 2.5.5 and pytest 9.2.0:

```powershell
$env:MPLCONFIGDIR = Join-Path $env:TEMP 'vf-mpl-cache'
.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider -W error -ra
```

**Final result: 1,317 passed in 54.95 seconds, 0 failed, 0 skipped.** The combined run includes 813 Phase 1 cases and 504 Phase 2 cases. Both [README examples](../README.md) ran successfully. The scratch example reopened and verified a 128-byte file.

| Acceptance evidence | Cases | Result |
|---|---:|---|
| [Exact transfers, offsets, lifecycle and OS errors](../tests/test_binary_file.py) | 47 | Passed |
| [All seven header kinds, independent fixtures and identities](../tests/test_file_header.py) | 150 | Passed |
| [Entry round trips, golden bytes, flags and malformed spans](../tests/test_record_codec.py) | 172 | Passed |
| [Truncation, failure propagation and preservation of existing bytes](../tests/test_binary_corruption.py) | 117 | Passed |
| [I/O accounting, verification, exports and cleanup](../tests/test_file_io_benchmark.py) | 18 | Passed |

The [plan's P02 gate](../IMPLEMENTATION_PLAN.md) requires exact 64-byte formats, round trips with independent golden fixtures, malformed input rejection and operation error propagation. All are satisfied. The planned performance experiment is also complete. See [EV-037 through EV-050](../PROGRESS.md).

## Performance review

The review reused [IO-001](decisions/file_io.md) on an Intel Core i5-1334U with 15.69 GiB RAM and Windows NTFS. It checked the script fingerprint, byte and call counts, all 156 summary time medians against 468 verified raw passes, and five PNG files. The full experiment was not rerun. The regression suite ran its small smoke case.

[Manifest](../benchmarks/results/file_io/20261225T095957779664Z/run_manifest.json) · [Raw data](../benchmarks/results/file_io/20261225T095957779664Z/raw.csv) · [Summary](../benchmarks/results/file_io/20261225T095957779664Z/summary.csv)

Median milliseconds per 100,000 records. Pairs show **one record / 4,096 records** per transfer. Random reads use individual calls. These cases exclude timed synchronization.

| Record bytes | Sequential read | Overwrite | Append | Random read |
|---:|---:|---:|---:|---:|
| 64 | 8,075.19 / 10.68 | 8,994.25 / 9.25 | 8,809.44 / 10.26 | 9,516.44 |
| 512 | 8,255.02 / 141.15 | 9,000.64 / 63.84 | 9,156.08 / 61.70 | 9,981.51 |
| 1,536 | 8,451.62 / 345.74 | 9,065.47 / 163.80 | 2,007.52 / 131.27 | 9,657.05 |

Batching reduced Python calls, size checks and seeks. For 64-byte reads the call count fell from 100,000 to 25. Random reads took 1.14–1.21 times the individual sequential time and included scatter into the destination buffer. The data were recently written and OS-cached. No physical device bandwidth was measured.

For 100,000 × 512 bytes in 100-record appends, median pass time was 187.64 ms with no timed synchronization. Flush every 100, every 1,000 and at the end took 184.34, 201.89 and 170.74 ms respectively. Corresponding flush-and-fsync passes took 1,690.25, 364.34 and 215.16 ms. Flush alone provides no durability barrier on this unbuffered stream. The fsync policies request 1,000, 100 and one file synchronizations respectively. They differ in how much data may be pending. File sync alone cannot publish a consistent collection.

Maximum sampled post-pass RSS was 330.61 MiB including Python and complete input and read buffers. It is neither an isolated storage cost nor a continuous peak. Seeded cases covered 1K, 10K and 100K records, with three measured passes each. Results varied substantially. For example, 1,536-byte overwrites at 100K took 48.28–184.40 ms at batch 1,000 versus 68.05–164.71 ms at batch 4,096. No universal optimum follows from this machine.

## Remaining limits and Phase 3 readiness

- Structural validation cannot detect an otherwise valid ID changing from 42 to 43. Checksums, independent ownership checks, JSON content and committed bounds are outside this layer.
- Exclusive owner coordination is required. Interrupted appends may leave tails. Rollback, atomic publication, recovery, real power loss, Linux behavior and cross-filesystem durability remain unverified.
- Maintenance items include keeping the signed file-position limit consistent across modules and checking benchmark result schemas as tooling grows. Full benchmark collection needs both extras and the repository-root command without isolated mode.
- Start transfer tuning near 1,000 contiguous rows and evaluate 4,096 for long runs. Include 100 for wide reads. Bound both rows and bytes. A 4,096-row block occupies 256 KiB, 2 MiB or 6 MiB at the tested widths before copies. Consider grouping sparse reads only after measuring that access pattern. Keep synchronization tied to the future commit boundary.

**P03-T01 — Base Storage Interface** is ready for separate work. The reviewed primitives support lifecycle, exact reads and append contracts without ANN dependencies. Phase 3 has not started.
