# Phase 3 completion report — Physical Storage Engine

**Technically complete · 26 December 2026 · reviewed through f633039.** All nine planned tasks meet the [Phase 3 gate](../IMPLEMENTATION_PLAN.md). The engine can persist and reconstruct records under explicit, trusted snapshot boundaries. A test fixture supplies those boundaries today. Public collection insertion, manifest publication, atomic multi-file commits and recovery remain future work.

## Architecture and interfaces

The [Phase 1 contracts](phase_1_completion.md) provide immutable identity, configuration, values, validation and exceptions. The [Phase 2 binary layer](phase_2_completion.md) supplies the file operations and codecs. Arrows below show dependencies. Each specialized store owns one BaseStore. Only the test harness coordinates the four files.

```mermaid
flowchart TD
  BR[BlockReader] --> MM[MemoryMapper]
  BR --> RD[RecordDirectory]
  MM --> VS[VectorStore]
  MM --> NP["NumPy read-only memmap"]
  RD --> RC[RecordCodec]
  RD --> BS[BaseStore]
  VS --> BS
  PS[PayloadStore] --> BS
  MS[MetadataStore] --> BS
  BS --> HC[FileHeaderCodec]
  BS --> BF[BinaryFile]
  HC --> BF
```

| Task | Reviewed implementation and responsibility |
|---|---|
| T01 | [BaseStore](../vectorforge/storage/base_store.py) validates rooted relative paths, schema and header identity. Exclusive create, read-only open by default, read_exact, append, physical_size, flush, flush_and_sync, close and context management. |
| T02 | [VectorStore](../vectorforge/storage/vector_store.py) offers append, append_rows, row_offset, read_row and read_rows. Reports physical and committed row counts separately. Checks dimensions, Float32 range, finiteness and metric constraints without normalization. |
| T03 | [PayloadStore](../vectorforge/storage/payload_store.py) uses append, append_many and read for exact original UTF-8 text. |
| T04 | [MetadataStore](../vectorforge/storage/metadata_store.py) exposes the same byte-span operations for strict JSON objects. Rejects malformed UTF-8, non-object roots, duplicate keys, nonfinite values and invalid Unicode. |
| T05 | [RecordDirectory and DirectoryLimits](../vectorforge/storage/record_directory.py) validate physical references. open reconstructs committed dictionaries. append and append_many reserve new ownership. lookup, resolve_row, active_rows, entry_count and active_count report committed state. |
| T06 | [MemoryMapper and MappingStats](../vectorforge/memory/memory_mapper.py) open, refresh and close one read-only snapshot. read_row, read_range and read_rows copy selected values. stats distinguishes logical, mapped and physical bytes. |
| T07 | [BlockReader and VectorBlock](../vectorforge/memory/block_reader.py) provide iter_blocks and iter_candidates over aligned read-only arrays of physical rows, public IDs and vectors. |
| T08 | [Integration fixtures](../tests/test_storage_integration.py) independently construct expected headers and bodies and exercise two reopen cycles, mixed records, isolation and failure cleanup. |
| T09 | [Workloads](../benchmarks/storage.py), [clean-process probes](../benchmarks/storage_memory.py) and [aggregation](../benchmarks/storage_report.py) measure real storage operations. See [method and evidence](storage_benchmark.md). |

The storage layer has no dependency on memory readers, ranking or ANN. Type hints, frozen data carriers, context managers and explicit validation separate responsibilities. Invalid arguments raise ValidationError, including DuplicateIDError for conflicting IDs. Invalid committed structure or decoded data raises CorruptStorageError. Unsupported versions use UnsupportedFormatError. Closed handles, read-only mutation and unresolved tails raise StorageError. A missing directory key returns None. The review found no implementation defect requiring a production change.

## Physical layout and record flow

All offsets are absolute bytes from file start. The immutable 64-byte little-endian header uses `<8sHHIIIQ16s16s`. It stores magic `VFORGE\x00\x00` at 0, version 1 at 8, kind at 10, header size at 12, dimensions at 16, element size at 20, generation at 24, canonical UUID bytes at 32 and 16 reserved zero bytes at 48. Only vectors carry nonzero dimensions here. No committed counters live in headers.

| File | Kind / element bytes | Body starting at byte 64 |
|---|---|---|
| vectors.vf | 1 / 4 | C-order little-endian Float32. Row r starts at 64 + 4Dr. Each row holds D values only. |
| payloads.vf | 2 / 1 | Concatenated strict UTF-8 document chunks. No trimming, normalization or delimiters. |
| metadata.vf | 3 / 1 | Concatenated compact UTF-8 JSON objects, ensure_ascii=False, allow_nan=False, separators comma and colon. |
| directory.vf | 4 / 64 | Entry i begins at 64 + 64i. Little-endian `<QQQQQQI12s`. |

Directory fields are uint64 ID, row, payload offset, payload length, metadata offset and metadata length at bytes 0, 8, 16, 24, 32 and 40. A uint32 flags word at 48 uses masks 2 for payload and 4 for metadata. Mask 1 is reserved for future tombstones and rejected in this insertion-only phase. Bytes 52–63 must be zero. Absent fields use a clear flag and (0, 0). Present empty text has a body offset and zero length. Empty metadata occupies two bytes for `{}`.

```mermaid
flowchart LR
  ID[Public vector ID] --> L["Committed ID → RecordLocation"]
  L --> R[Physical row]
  R --> V["vectors.vf · 64 + 4Dr"]
  L --> P["payloads.vf · offset and byte length"]
  L --> M["metadata.vf · offset and byte length"]
  R --> O["Committed row → owner ID"]
  O --> B["Visible block with aligned IDs"]
  V --> B
```

1. Validate input and uniqueness. Append embeddings and both optional fields separately. Construct entries from returned rows, spans and presence bits. Validate proposed bounds before appending directory entries. The writer reserves staged IDs and rows separately from both committed maps.
2. A newly created store exposes only its header. Appends, flush and file synchronization leave visibility unchanged. A short committed file is corruption. An extra suffix is invisible and prevents further append on reopen until externally reconciled. A failed transfer may leave a partial tail.
3. Close and reopen with the expected UUID, generation, vector count, two byte ends, directory count and optionally active count. Decode bounded directory chunks and reject out-of-range references, duplicate IDs and conflicting row owners. No application-level record fetch is required to build the maps.
4. Look up an ID and read the referenced embedding and optional spans. The [README walkthrough](../README.md#reopen-a-stored-document-chunk) checks a complete record. For numerical scans, resolve committed row owners first and defer optional content.

## Mapping, iteration and cost

The mapper borrows the validated read-only file stream, skips the 64-byte header and maps shape (committed rows, D). Zero rows skip mapping. The operating system controls page residency. Returned copies survive close. Refresh releases the old mapping before reopening. Failed refresh leaves the mapper closed. Release mapped readers before resizing, replacing or truncating files.

BlockReader requires matching UUID, generation and vector count. It borrows open handles and detects session changes. The caller must ensure snapshot consistency and serialize use. A scan visits ascending physical positions in a half-open interval, skipping unowned rows. Candidates preserve order and repeats. Validation is lazy, so a late invalid candidate may follow valid results. Contiguous selections use read_range. Others use read_rows. The default bound is 4,096 visible rows, with a final short block if needed.

| Operation | Time | Additional space |
|---|---|---|
| Vector row offset / read | O(1) / O(D) | O(1) / O(D) |
| Text or JSON encode/decode | O(L) for L encoded bytes and ordinary JSON objects | O(L) including decoded content |
| Directory reconstruction for E entries | Expected O(E) | O(E) maps plus bounded input buffer |
| ID or row lookup / active_rows copy | Expected O(1) / O(E) | O(1) / O(E) |
| Batch staging | Linear in encoded bytes and record count on average | Caller-sized buffers plus O(S) reservations for S staged records |
| Map initialization | Constant application setup, no matrix scan | Constant application metadata plus O(ND) virtual range |
| K-row mapped request | O(KD) | O(KD) output and bounded transfer scratch |
| Block scan or gather | Expected O(R + AD) for R inspected and A emitted occurrences | O(BD + B) for block bound B, excluding existing maps, source and retained blocks |

## Verification and gate

The Windows review used Python 3.13.7 and NumPy 2.5.5 with development and benchmark extras. From the checkout, set MPLCONFIGDIR to a writable temporary directory. Exact commands are recorded as EV-069 and EV-070 in [PROGRESS.md](../PROGRESS.md).

| Suite | Passed | Failed | Skipped | Elapsed |
|---|---:|---:|---:|---:|
| Nine Phase 3 modules, including 26 integration and 5 benchmark cases | 405 | 0 | 0 | 28.31 s |
| Complete Phase 1–3 suite, including the focused cases | 1,722 | 0 | 0 | 47.95 s |

Warnings were errors. All three README Python examples ran successfully. No student assessment was conducted.

| Required check | Verification | Result |
|---|---|---|
| Consistent four-file association | test_complete_snapshot retrieves by ID twice after reopen and compares original vectors, chunks and metadata. | Pass |
| Multibyte offsets and nonsequential IDs | Independent file bytes include Hindi, Japanese, emoji, combining characters, zero and maximum uint64 IDs, absent and empty fields. | Pass |
| Empty and large block access | Empty mapping, 16,401-row bounded scan and gather, plus 10,003 × 128 integration scan with a 19-row final block. | Pass |
| Approved file layout | Independent full-file packing, identity and truncation tests on all four files, invalid directory references and invisible suffix checks. | Pass |
| Lifecycle and benchmark deliverables | Refresh invalidation, Windows rename and unlink after closure, 54 verified write trials and 18 paired memory observations. | Pass |

## Measured engineering conclusions

STO-001 ran on one Windows 11 NTFS host with an i5-1334U, synthetic dense records, seed 42, three trials and OS-managed caching. The review checked the benchmark source hash and recomputed timing, throughput and allocation medians for all 282 [summary rows](../benchmarks/results/storage/summary.csv) from 846 [trial rows](../benchmarks/results/storage/trials.csv). This review reused the recorded experiment. See [plots, P95s and limitations](storage_benchmark.md).

| Rows | Four-file MB, 128D / 384D | Individual write s | 4,096 batch write s | Directory rebuild ms |
|---:|---:|---:|---:|---:|
| 1,000 | 0.957 / 1.981 | 0.485 / 0.913 | 0.133 / 0.094 | 21 / 20 |
| 10,000 | 9.590 / 19.830 | 11.129 / 7.761 | 1.324 / 0.793 | 176 / 184 |
| 100,000 | 96.106 / 198.506 | 61.708 / 69.461 | 6.941 / 7.760 | 1,586 / 1,700 |

All pairs below follow 128D / 384D order at 100k.

- Start offline ingestion at 4,096 records. With one final sync per file the median speedups were 8.89× / 8.95×. A 256-record budget took 7.970 / 8.273 s. Metadata processing dominated the larger batch at 5.172 / 5.633 s. Profile JSON validation and encoding before optimizing.
- Median ID lookup took 3.1 / 3.9 µs, payload retrieval 53.3 / 63.8 µs, metadata 77.1 / 94.0 µs and full retrieval 216.25 / 267.25 µs. Defer document and JSON reads until required.
- Individual sequential / random medians were 66.45 / 74.60 µs for 128D VectorStore and 81.20 / 88.00 µs for 384D. Corresponding mapped values were 65.60 / 73.50 and 79.40 / 84.50 µs. Ordered lists of 4,096 indices across the full dataset took 160 / 380 ms via coalesced ordinary reads versus 210 / 543 ms via mapped gathers. Access strategy matters.
- Across 256, 1,024, 4,096, 8,192 and 16,384 rows, 128D scans at 4,096 reached 372k vectors/s, close to 373k at 8,192 with half the traced peak. At 384D try 256 first (209k/s). Shuffled gathers peaked at 1,024 / 256 (267k / 178k per second). A 16,384-row gather reached 17.32 / 50.88 MB of first-block traced allocation. Recheck once real scoring or clustering changes the workload.
- Logical vectors used 51.2 / 153.6 MB, with 64 additional bytes in each mapping span. Map setup took 1.76 / 2.33 ms. In [fresh workers](../benchmarks/results/storage/memory.csv) mapping added about 29 KB initially, while sampled whole-process scan RSS peaked at 126.31 / 230.57 MB. The directory retained about 32.08 MB traced versus 6.40 MB on disk. Budget both directory and resident pages per open collection.
- Three synthetic trials cannot establish cold-disk bandwidth, production latency or search speed. RSS includes other allocations and tracing omits some native memory. The optional million-row run was omitted.

## Technical debt and Phase 4 readiness

- The single-owner design requires stable paths and pinned storage. Windows can deny replacement of mapped files. POSIX concurrent truncation can cause SIGBUS even after a size check. Linux and Python 3.12 were not exercised in this review.
- Explicit close uses NumPy's private _mmap handle. Retest on upgrades. Internal session tokens, stream accessors and shared private validation functions couple the modules. Keep regression coverage if these internals change.
- Bounds cannot prove that valid-looking content belongs to the intended record. No persistent checksums, automatic repair, tombstone lifecycle or version updates are provided. Lowering byte limits can restrict reads of existing chunks. Whole caller-supplied write batches must fit memory.
- The next task is **P04-T01 — Collection Catalog Manager**. Preserve UUID-based identity, validate each opened generation and reuse compatible handles. Cross-collection naming, coordinated publication and recovery remain outside this review. Phase 4 has not started.

## Student understanding checklist

For independent practice before evaluation. No answers or scores have been recorded.

- [ ] Draw the four files and explain why logical ID, vector row and entry index can differ.
- [ ] Calculate a row offset and decode a 64-byte entry, including endianness, flags and reserved bytes.
- [ ] Derive UTF-8 byte spans for multilingual text, absent text, empty text and an empty JSON object.
- [ ] Rebuild both dictionaries by hand and explain duplicate ownership rejection and memory cost.
- [ ] Demonstrate why a staged suffix stays invisible after fsync and what a future manifest must supply.
- [ ] Explain virtual mapping versus RSS and show when to release or refresh a mapping.
- [ ] Trace a partial block and a repeated candidate through visibility checks and justify the memory bound.
- [ ] Reproduce one timing comparison and explain the effects of page caching and batch size.
