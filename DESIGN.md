# VectorForge — Technical Design Specification

**Version:** 1.0 (proposed implementation baseline)  
**Date:** 23 December 2026  
**Project:** ACM Student Chapter, IIT Roorkee — Building a Vector Search Engine from Scratch  
**Status:** Design only; no implementation, test results or performance claims are implied.

## 1. Purpose and scope

VectorForge is an embedded, general-purpose, persistent vector search engine. It accepts numerical embeddings, uniquely identifies them, stores optional original content and metadata, builds its own search indexes, and retrieves the nearest records. The core must work equally well for documents, images, recommendations and other vector workloads.

This specification complements AGENTS.md (revision read on 23 December 2026). The Python/NumPy baseline supersedes the earlier C++-first architecture PDF. AGENTS.md governs the development workflow and allowed dependencies; this document defines technical behavior. Changes to either baseline require review and approval.

### 1.1 Goals

- Independently implement cosine similarity, Euclidean distance, dot product, exact search, K-Means and IVF.
- Implement custom binary vector, payload, metadata, directory and index formats.
- Keep actual chunk text in the collection, associated with its embedding and metadata.
- Support configurable dimensions, unique IDs, bulk insertion, Top-K retrieval, disk persistence and index reload without retraining.
- Provide bounded working-memory search, reproducible benchmarking and a practical document retrieval demo.
- Keep storage, computation, indexing and application integrations independently replaceable.

### 1.2 Non-goals for the first release

Distributed storage, multi-process writes, network replication, general SQL, full ACID transactions, authentication, arbitrary binary payloads, a custom filesystem, WAL, custom buffer pool, GPU kernels and production-grade multi-tenant security are outside v1. LSH, HNSW, deletion, updates, compaction, metadata secondary indexes, quantization and parallelism are extensions, not mandatory submission gates.

### 1.3 Requirements traceability

| Requirement | Implementation | Acceptance evidence |
|---|---|---|
| FR1 unique IDs and dimensions | CollectionSchema, VectorRecord, directory | Duplicate and dimension rejection |
| FR2 three metrics | computation modules | Independently calculated fixtures |
| FR3 exact search | BruteForceIndex | Reference-ranked fixtures |
| FR4 ANN from scratch | IVF and custom K-Means | Selective probe and exhaustive-probe tests |
| FR5 configurable Top-K | TopKSelector | K boundaries, ties and ordering |
| FR6 bulk insertion/build | Collection, CommitManager, IVF | Atomic batch, build tests |
| FR7 disk save/load | Manifest, binary stores, IndexSerializer | Round-trip results without retraining |
| FR8 user interface | Python SDK and minimal CLI | Runnable examples |
| FR9 comparative benchmark | Benchmark runner | Raw metrics and plots for 1K/10K/100K |
| FR10 practical application | Document semantic search | Query returns real chunk and source |
| Deliverables | README, DESIGN, tests, scripts, results, demo | Reproducible public repository; accessible video <= 10 minutes |

## 2. Technology decisions

| Area | Selected technology |
|---|---|
| Core | Python 3.12+, NumPy |
| Models | dataclasses, Enum, typing, pathlib, uuid |
| File I/O | os, io, struct, mmap / numpy.memmap |
| Metadata/configuration | UTF-8 JSON using json |
| Locking | threading.RLock, process-local coordination |
| Testing | pytest, temporary directories and seeded fixtures |
| Benchmarking | perf_counter_ns, psutil, NumPy, Matplotlib |
| SDK, CLI | Native Python package, argparse |
| Optional REST | FastAPI, Pydantic, Uvicorn |
| Demo | PDF/Word parser, Sentence Transformers, optional python-docx and LLM |
| Packaging | pyproject.toml, venv, Git |
| Native optimization | C++/pybind11 only after profiling and approval |

Use standard data structures and numerical primitives, not ready-made implementations of the required algorithms. No FAISS, ChromaDB, Pinecone, Milvus, Annoy, hnswlib, scikit-learn clustering/nearest-neighbor routines, or external database for core storage. No pickle. NumPy dot/matmul, reductions and partition primitives are permitted; the student implements metric formulas, clustering, retrieval and indexing logic.

Linux/WSL2 is the reference environment for durability experiments. Windows is supported only to the extent verified by tests; directory synchronization and replacement semantics must be documented separately. AI assistance must respect the competition's rules as described in AGENTS.md.

## 3. System architecture

The diagrams are Mermaid source for repository rendering, with plain-text descriptions and contracts below.

```mermaid
flowchart TD
    APP["Document / image / recommendation applications"] --> SDK["Python SDK / CLI / optional REST"]
    SDK --> DB["Database and Collection Controller"]
    DB --> CAT["Catalog and Schema"]
    DB --> WRITE["Write Coordinator"]
    DB --> QUERY["Query Executor"]
    WRITE --> VALID["Schema / Record Validator"]
    WRITE --> COMMIT["Commit and Recovery Manager"]
    QUERY --> PLAN["Query Planner"]
    PLAN --> EXACT["Exact scan"]
    PLAN --> IVF["IVF index"]
    IVF --> TRAIN["Custom K-Means / spherical K-Means"]
    EXACT --> MATH["Similarity and Top-K"]
    IVF --> MATH
    QUERY --> RESULT["Result builder / metadata filters"]
    WRITE --> STORE["Collection Storage"]
    EXACT --> STORE
    IVF --> STORE
    RESULT --> STORE
    STORE --> V["VectorStore"]
    STORE --> P["PayloadStore"]
    STORE --> M["MetadataStore"]
    STORE --> D["RecordDirectory"]
    V --> MAP["Memory mapping / block reader"]
    P --> IO["Binary I/O and codecs"]
    M --> IO
    D --> IO
    MAP --> DISK["Persistent collection files"]
    IO --> DISK
    CAT --> DISK
    COMMIT --> DISK
    IVF --> SERIAL["Index serializer"]
    SERIAL --> DISK
```

### 3.1 Module responsibilities

| Package | Responsibility | Dependencies |
|---|---|---|
| core | Enums, immutable schema, models, config, errors, validation | stdlib, NumPy |
| catalog | Collection registry and manifest validation | core, filesystem |
| storage | Headers, binary I/O, fixed and variable records, directory | core |
| memory | Read-only memmaps and bounded vector blocks | storage |
| consistency | Atomic publication, recovery, later compaction | storage, catalog |
| computation | Similarity formulas, normalization, Top-K | core, NumPy |
| indexes | Exact and IVF build/search, persisted indexes | storage, computation |
| query | Index eligibility, filtering, ranking, results, stats | indexes, storage |
| database / collection | Public lifecycle and operation coordination | all core packages |
| applications | Documents, embeddings, retrieval, optional generation | SDK only |
| benchmarks / tests | Measurement and correctness | public/internal interfaces as relevant |

No reverse dependency from core to application, API, CLI or evaluation tools. Storage does not call ANN algorithms. Indexes refer to a source snapshot and do not own the primary vectors or payloads.

## 4. Logical model and API data contracts

```mermaid
classDiagram
    Database "1" *-- "*" Collection
    Collection "1" *-- "1" CollectionSchema
    Collection "1" *-- "1" CollectionManifest
    Collection "1" *-- "1" RecordDirectory
    Collection "1" o-- "*" BaseIndex
    RecordDirectory "1" o-- "*" RecordLocation
    Collection ..> VectorRecord : accepts / returns
    Collection ..> SearchQuery : validates
    Collection ..> SearchResult : returns
    BaseIndex <|-- BruteForceIndex
    BaseIndex <|-- IVFIndex
    BaseIndex ..> Snapshot : reads
    IVFIndex ..> IndexConfig
```

These are logical classes, not object serialization formats. Use dataclasses for small value records, typed NumPy arrays for numerical payloads and immutable schemas/configurations. Do not rely on dataclass-generated equality for ndarrays (use explicit array equality where needed).

### 4.1 Core enumerations

| Enum | Canonical values |
|---|---|
| DistanceMetric | cosine, euclidean, dot_product |
| DataType | float32 (v1 on disk) |
| IndexType | brute_force, ivf, lsh, hnsw |
| StorageType | contiguous (v1); in_memory only for tests/reference, paged/segmented future |

Optional enum values do not imply implemented features. Requests for unsupported features must raise a clear error, except explicitly documented exact fallbacks.

### 4.2 Models

| Model | Fields and invariants |
|---|---|
| CollectionSchema | collection_id UUID; name str; dimensions positive int; dtype Float32; metric DistanceMetric; embedding_model and embedding_model_version optional str; created_at UTC ISO 8601; schema_version=1 |
| VectorRecord | vector_id uint64-compatible int; embedding contiguous 1-D Float32 ndarray; payload str or None; metadata dict or None |
| RecordLocation | vector_id, vector_row, payload_offset, payload_length, metadata_offset, metadata_length, flags |
| SearchQuery | query_vector ndarray; top_k positive int; index_type optional; nprobe optional; filter optional; include_payload/include_metadata bool; guarantee_coverage bool (default false) |
| SearchResult | vector_id int; score float; rank int starting at 1; payload and metadata optional |
| SearchStats | requested_index, actual_index, fallback_reason, candidate_count, distance_count, centroid_distance_count, eligible_count_examined, elapsed_ns, returned_count, source storage generation and commit |
| IndexConfig | type, metric, nlist/nprobe, maximum iterations, tolerance, seed; source snapshot identity when built |
| CollectionManifest | format_version, storage_generation, commit_sequence, committed_vector_rows, active_vector_count, directory_entries, payload_committed_bytes, metadata_committed_bytes, index or null |
| Snapshot | schema, manifest, committed directory view, read-only vector mapping, generation identity |

Public search returns ordered SearchResult objects; an optional search_with_stats() returns results and SearchStats together. This preserves the initial SDK example. Results include only requested payload/metadata; distinguish not requested from absent via inclusion flags at the API level.

### 4.3 Embedding compatibility

One collection is a single compatible vector space. Dimensions, dtype, metric and embedding model identity/revision are immutable. Many documents can contribute records to one collection. Never mix incompatible embedding spaces merely because dimensions match. VectorForge cannot infer model identity from numbers; the caller must enforce compatibility. Changing model requires a new collection.

Example logical record:

```python
VectorRecord(
    vector_id=10001,
    embedding=embedding,  # 384 float32 values
    payload="Actual text extracted from a document.",
    metadata={"document_id": "DOC001", "document_name": "AI.pdf",
              "chunk_number": 15, "page_start": 12, "page_end": 13}
)
```

### 4.4 Validation and exceptions

- IDs: Python/NumPy integer, excluding bool; range 0 to 2**64-1. Unique among active records in a collection. Reject duplicates inside a batch.
- Vectors: real numeric 1-D sequence or array, exact D elements. Reject bool, complex, object/string data, NaN and infinity. Convert to contiguous Float32 and recheck finite values (conversion may overflow). Copy caller-owned input before commit; never mutate the caller's array.
- Cosine: reject zero-norm vectors and queries; compute norm in Float64 to avoid Float32 underflow/overflow. Euclidean and dot product accept zero vectors.
- Payload: None or valid UTF-8 string; empty string is distinct from None. Metadata: None or JSON object with string keys, recursively JSON-compatible values, finite numbers, strict serialization, no custom objects.
- K: positive integer excluding bool. Return at most K; empty collection returns empty. K greater than active/eligible count is valid.
- Collection names: nonempty, unique case-sensitive names, no path separators, NUL, traversal components or control characters. Physical paths use UUIDs, not names.
- Reject invalid config, unsupported metric or incompatible index parameters.

Error hierarchy: VectorForgeError; ValidationError; DuplicateIDError; CollectionExistsError; CollectionNotFoundError; RecordNotFoundError; UnsupportedFeatureError; StorageError; CorruptStorageError; UnsupportedFormatError; StaleIndexError (internal); CommitUncertainError. Preserve original causes when wrapping I/O errors. Never silently reset corrupt data.

## 5. Physical storage

### 5.1 Collection layout

```text
<data_root>/
  catalog.json
  collections/<collection_uuid>/
    schema.json
    manifest.json
    storage/generation_001/
      vectors.vf
      payloads.vf
      metadata.vf
      directory.vf
    indexes/ivf/generation_001/
      index_header.json
      centroids.vf
      cluster_offsets.vf
      cluster_members.vf
```

Original PDFs/Word files stay in application-managed storage, optionally referenced by metadata. Actual chunk text stays in the collection. All offsets below are byte offsets from the beginning of the respective file.

```mermaid
flowchart LR
    ID["Public vector ID"] --> DIR["In-memory ID directory"]
    DIR --> E["64-byte directory entry"]
    E -->|"row"| V["vectors.vf | fixed D floats"]
    E -->|"offset + length"| P["payloads.vf | UTF-8 chunk"]
    E -->|"offset + length"| M["metadata.vf | JSON"]
    MAN["manifest.json | committed bounds"] --> DIR
    MAN --> V
    MAN --> P
    MAN --> M
```

### 5.2 Common binary header (64 bytes, format version 1)

This concrete layout finalizes the previously proposed 64-byte convention. All integer fields are little-endian; floating point is IEEE 754 binary32 little-endian. Never serialize Python object memory or native-dependent structures.

| Offset | Size | Field | Definition |
|---:|---:|---|---|
| 0 | 8 | magic | ASCII VFORGE followed by two NUL bytes |
| 8 | 2 | version | uint16, 1 |
| 10 | 2 | file_kind | uint16, see table |
| 12 | 4 | header_size | uint32, 64 |
| 16 | 4 | dimensions | uint32, D for vector/centroid, otherwise 0 |
| 20 | 4 | element_size | uint32, 4 for vector/centroid, 8 for offsets/members, 64 for directory, 1 for byte streams |
| 24 | 8 | generation | uint64, storage or index generation number |
| 32 | 16 | collection_uuid | UUID bytes in canonical RFC byte sequence, not integer little-endian |
| 48 | 16 | reserved | zero |

Python struct format: `<8sHHIIIQ16s16s` (64 bytes). Magic literal: `b"VFORGE\x00\x00"`.

| file_kind | value |
|---|---:|
| vectors | 1 |
| payloads | 2 |
| metadata | 3 |
| directory | 4 |
| centroids | 5 |
| cluster_offsets | 6 |
| cluster_members | 7 |

Header is immutable after file creation. Counts are in committed manifest or index header, not file header. Validate identity, kind, version, reserved bytes, dimensions, element size and generation when opening. Reject unsupported versions and impossible lengths. Optional checksums can be introduced in a new format version; v1 structural checks do not detect every bit flip.

### 5.3 vectors.vf

File body is a row-major dense Float32 matrix. No ID or status bytes are mixed with numerical values.

- Row size = 4D bytes.
- Byte offset for physical row r = 64 + 4Dr.
- Committed length = 64 + 4D * committed_vector_rows.
- Example: D=384, one million vectors require 1,536,000,064 bytes (1.536 GB decimal) before other files.

Map committed rows using dtype '<f4', offset 64, shape (N,D), mode 'r'. For N=0 return an empty ndarray rather than mapping an empty data region. The underlying file can have an uncommitted tail; it is never searchable.

### 5.4 payloads.vf and metadata.vf

Each starts with the common header. Body is an append-only concatenation of encoded UTF-8 byte sequences. Payload is raw text; metadata is strict JSON (ensure_ascii=False, allow_nan=False, compact separators). No delimiter, length prefix or JSONL scan is required because the directory holds offsets and lengths.

- Absent field: presence flag clear, offset=0, length=0.
- Present empty payload: flag set, length=0; offset at current append position >=64.
- Present empty metadata object: UTF-8 '{}', 2 bytes.
- Bound reads by committed length; decode strict UTF-8, parse metadata and require JSON object.
- Limit individual payload and metadata sizes via configurable validation (defaults 1 MiB each). Reject oversize before writing; document changing limits.

### 5.5 directory.vf

64-byte header followed by append-only fixed 64-byte entries.

| Offset | Field | Type | Bytes |
|---:|---|---|---:|
| 0 | vector_id | uint64 | 8 |
| 8 | vector_row | uint64 | 8 |
| 16 | payload_offset | uint64 | 8 |
| 24 | payload_length | uint64 | 8 |
| 32 | metadata_offset | uint64 | 8 |
| 40 | metadata_length | uint64 | 8 |
| 48 | flags | uint32 | 4 |
| 52 | reserved | zero bytes | 12 |

Struct format: `<QQQQQQI12s`.

Flags: bit 0 = tombstone; bit 1 = has payload; bit 2 = has metadata; all other bits zero. Live record with neither optional field has flags=0. Tombstone (future deletion) uses flags=1 with all offsets/lengths zero and vector_row=UINT64_MAX; only the ID is meaningful. A tombstone is invalid in the insertion-only milestone until deletion is enabled.

At open, read committed entries in sequence; latest version of each ID wins. Build a dictionary ID -> location and a row -> ID mapping for active records; latter can use a compact array/bitmap plus ID array instead of a second Python dict. Validate row bounds, presence flags, offsets, lengths, no conflicting live-row ownership, and active count. Expected O(1) ID lookup; O(E) directory reconstruction for E entries. The directory is authoritative for active records; row position is not public identity.

### 5.6 Manifest and schema

schema.json contains CollectionSchema; is immutable. catalog.json contains format_version and collection name -> UUID registry. Manifest JSON example:

```json
{
  "format_version": 1,
  "storage_generation": 1,
  "commit_sequence": 102,
  "committed_vector_rows": 100000,
  "active_vector_count": 100000,
  "directory_entries": 100000,
  "payload_committed_bytes": 80456789,
  "metadata_committed_bytes": 12034567,
  "index": {
    "type": "ivf",
    "generation": 1,
    "built_for_commit": 102,
    "storage_generation": 1
  }
}
```

Committed byte counts include 64-byte headers. Vector and directory file committed lengths are derived from row/entry counts. Initial generation=1, commit=0, rows/active/entries=0, payload and metadata bytes=64, index=null. All counts are nonnegative integers with checked offset arithmetic. Manifest is the sole visibility boundary. Index publication alone does not increment the data commit sequence. Use separate monotonically increasing index generation numbers, never overwrite a published generation.

### 5.7 Storage contracts

| Component | Methods (conceptual) |
|---|---|
| BinaryFile | open/create, read_exact(offset,size), write_all(offset,bytes), append, size, truncate, flush_and_sync, close |
| FileHeaderCodec | encode(header), decode(bytes), validate(expected_identity) |
| RecordCodec | encode_directory(location), decode_directory(bytes) |
| VectorStore | append_rows(matrix), map_committed(row_count), read_rows(rows), iter_blocks(snapshot,block_rows) |
| PayloadStore | append(text)->offset,length; read(offset,length,limit)->str |
| MetadataStore | append(dict)->offset,length; read(offset,length,limit)->dict |
| RecordDirectory | append(entries), load(entry_count), lookup(id), active_rows(), resolve_row(row) |
| ManifestManager | read(), validate(), publish_atomic(manifest) |
| CommitManager | commit_batch(records), recover(), get_snapshot() |

Short reads/writes and interruptions must be handled explicitly. Use context managers. Only the write coordinator is allowed to mutate collection files; no independent store append is a public durable insertion.

## 6. Consistency, persistence and lifecycle

### 6.1 Concurrency baseline

One engine process owns a data root; concurrent independent processes are unsupported. Use an exclusive root ownership guard on the reference platform (OS advisory lock, released on process exit; not a stale PID file alone), and a process-local lock around catalog operations. Each collection uses an RLock to serialize reads and writes for v1; a query/build/save holds the lock for its entire snapshot operation. No long-lived mutable views escape the engine. This conservative baseline makes pinning, mapping refresh and recovery simple. Reader concurrency/pinned snapshots may be introduced later only with generation retention.

### 6.2 Create collection

Under catalog lock: validate schema/name, create UUID-named staging directory, write schema/headers/empty manifest, fsync files and created directories, rename into collections directory, sync directory, then publish new catalog atomically. A crash before catalog publication may leave an unregistered orphan, which is reported and cleaned only with exclusive ownership. Catalog entries pointing to missing committed files are corruption.

### 6.3 Insert/bulk insert state machine

```mermaid
sequenceDiagram
    participant A as SDK
    participant C as Collection / CommitManager
    participant S as Stores and Directory
    participant M as Manifest
    A->>C: insert or bulk_insert
    C->>C: lock; validate whole batch and IDs
    C->>S: append vectors, payloads, metadata
    C->>S: append directory entries
    C->>S: flush and fsync all changed files
    C->>M: write temp, fsync, atomic replace
    C->>M: sync parent directory
    C->>C: refresh committed directory and memmap
    C-->>A: acknowledge committed records
```

1. Capture committed manifest and old file lengths under lock. Validate every record and batch duplicate before first append.
2. Encode bounded batches; append vector rows, payloads and metadata, then directory entries. No overwrite of committed regions.
3. Sync affected files. Construct new manifest with updated lengths, active count and commit_sequence+1. Set index=null (or retain old descriptor only as explicitly stale internal diagnostic; never eligible for query).
4. Write temporary manifest in same directory, flush/fsync, atomically replace current manifest, sync parent directory where supported.
5. Refresh in-memory directory/mappings; acknowledge only after publication and durability boundary. Empty batch is a no-op.
6. On definite pre-publication failure, roll back tails to old committed lengths with exclusive access, sync as needed. On uncertain replacement or sync outcome, mark handle unavailable, reopen/recover, report CommitUncertainError; do not blindly retry or truncate based on stale state.

A batch is logically all-or-nothing. Very large initial batches are constrained by available input/validation memory; later staging may improve this. The design is not a full transaction system.

### 6.4 Recovery

On open: acquire ownership, load catalog/schema/manifest; validate expected files/header identities; compare physical sizes against committed lengths. Short committed files are corruption. Longer files are uncommitted tails: truncate only with exclusive access and no mapped readers. Rebuild directory and active-row visibility, validate referenced offsets, open memmap. Unreferenced temporary manifests or index generations can be cleaned under lock. If an index is missing, corrupted or stale, disable it, report reason and use exact search (primary storage corruption remains fatal).

| Failure point | Visible state on recovery |
|---|---|
| Before any append | Previous committed state |
| During any append or data-file sync | Previous manifest; discard tails |
| After sync before manifest replacement | Previous committed state |
| During/after manifest replacement | Read actual surviving manifest; either previous or new valid commit |
| After durable publication before acknowledgment | New commit; client reconciles via IDs |
| During index construction | Previous valid index if still current, otherwise exact |

Test interruption separately from actual power-loss assumptions. POSIX same-filesystem replace and directory fsync are reference durability operations; other environments may provide weaker guarantees.

### 6.5 Updates, deletion and compaction (extension)

Append replacement vector/payload/metadata and a newer directory entry, or tombstone. Latest committed entry determines live rows. Increment commit and invalidate index as for insertion. Existing active ID insertion is rejected; explicit update permits it. Reinsertion after deletion is allowed if no active ID exists. Compaction copies live records into a new storage generation, rewrites directory locations, validates and syncs all files, atomically publishes new manifest with incremented commit; old index is invalid because row IDs changed. Retire old generation only after all readers/maps close. Never reuse old record slots in-place.

### 6.6 Save/load

Save under collection lock: copy schema, committed file prefixes, manifest and only the valid matching index generation into a staged destination. Validate, sync and publish destination; reject existing destination by default. Load validates the complete snapshot, assigns it to the destination catalog without retraining (preserve collection UUID; reject name/UUID conflict), and publishes catalog last. No unsafe archive extraction. Refuse overlapping source/destination paths.

## 7. Memory management and computation

Read-only memmap delegates residency to the OS page cache, not a custom buffer pool. A configurable block_rows (default 4096) bounds vector batch work; directory and IVF lists initially fit in RAM. Avoid whole-dataset copies when normalizing or assigning clusters. Candidate gather is done in bounded chunks; sorted physical row order can improve locality without changing tie rules. Measure process RSS and logical allocated bytes; mapped file size is not resident memory.

### 7.1 Metric formulas

For query q and vector x:

- Dot product: sum(q_i*x_i); larger is better.
- Euclidean: sqrt(sum((q_i-x_i)^2)); smaller is better.
- Cosine: dot(q,x)/(sqrt(sum(q_i^2))*sqrt(sum(x_i^2))); larger is better.

Implement simple scalar-loop references and optimized NumPy block kernels. Use Float64 accumulation / intermediate arithmetic as the correctness-first baseline; convert only the current block, not the entire mapped dataset. Clamp cosine round-off to [-1,1]. Euclidean can rank squared distances and take square roots for returned scores; do not report squared distances as ordinary Euclidean. Never normalize dot-product data. Later Float32/BLAS optimization must be measured against the reference and documented for rounding/tie differences.

### 7.2 Top-K contract

Define ranking key (-score, vector_id) for cosine/dot; (distance, vector_id) for Euclidean. Ascending keys are best. For each block:

1. Compute scores, keeping IDs paired with scores.
2. Select at most K using NumPy partition or fixed-size heap; for partition, include all ties at the boundary long enough to choose smallest IDs (plain argpartition is insufficient).
3. Merge with previous global Top-K (at most 2K entries) using the same rule.
4. Sort final entries by ranking key and assign rank starting at 1.

Implement a full-sort reference and test optimized selection against it. NaN cannot enter ranking. Exact distance ties are deterministic. Expected partition cost O(B), plus sorting selected K candidates O(K log K); heap variant O(B log K). Worst-case ties can require O(B) additional work. Bounded working space O(BD+B+K), excluding storage/index state.

## 8. Exact search and query execution

```mermaid
flowchart TD
    Q["SearchQuery"] --> VALID["Validate query and schema"]
    VALID --> SNAP["Acquire committed snapshot"]
    SNAP --> PLAN{"Current supported ANN requested?"}
    PLAN -->|No / stale / unsupported metric| EXACT["Scan active rows in blocks"]
    PLAN -->|Yes| ANN["Select IVF clusters and candidate rows"]
    EXACT --> F["Filter eligible records"]
    ANN --> F
    F --> SCORE["Compute exact candidate scores"]
    SCORE --> TOP["Merge deterministic Top-K"]
    TOP --> C{"Coverage requested and insufficient?"}
    C -->|Yes, ANN| EXACT
    C -->|No| R["Fetch requested payloads and metadata"]
    R --> RET["Return ranked results and optional stats"]
```

The planner uses exact when no current valid index is available, brute_force is requested, or dot-product ANN is unsupported. Unknown index types or invalid parameters raise validation/unsupported errors; a known stale or incompatible built index falls back with a reason in stats. IVF candidate scoring is exact but global retrieval remains approximate. For metadata predicates in the extension, filter before ranking; optional equality predicates initially, no arbitrary code evaluation. If guarantee_coverage is true, execute exact search when ANN cannot supply K eligible results; this guarantees count where possible, not globally exact nearest neighbors when ANN already returns K. Caller can explicitly request brute_force for exact neighbors.

Exact algorithm:

```text
best = empty
for active_rows in snapshot blocks:
    eligible = apply_filter(active_rows)
    scores = metric(query, read_vectors(eligible))
    best = merge_top_k(best, scores, eligible IDs, K)
return assemble(best)
```

Distance computation O(ND); N active records (scan can additionally traverse physical rows with tombstones). Build O(1) beyond storage/directory preparation, no trained index. Exact search generates benchmark ground truth.

## 9. ANN: IVF implementation

### 9.1 Index data model

IVF partitions vectors into C=nlist clusters. Centroids shape (C,D); offsets shape (C+1,), member rows shape (N,). Cluster c owns members[offsets[c]:offsets[c+1]]. Each active physical row belongs to exactly one cluster.

```mermaid
flowchart LR
    X["Committed active vectors"] --> KM["Custom K-Means training"]
    KM --> C["Centroids"]
    C --> ASSIGN["Assign every active row"]
    X --> ASSIGN
    ASSIGN --> LIST["Flat members + offsets"]
    Q["Query"] --> NEAR["Score centroids"]
    C --> NEAR
    NEAR --> PROBE["Choose nprobe clusters"]
    LIST --> PROBE
    PROBE --> RANK["Exact candidate scoring + Top-K"]
    X --> RANK
```

### 9.2 Parameters

| Parameter | Default / rule |
|---|---|
| nlist | max(1,floor(sqrt(N))) for nonempty data; must be <= N |
| nprobe | min(8,nlist); integer 1..nlist |
| max_iterations | 50; positive integer |
| tolerance | 1e-4; finite nonnegative |
| seed | 42; explicit nonnegative integer |
| supported metrics | Euclidean and cosine |
| dot product | Exact fallback; no unjustified Euclidean proxy |

Reject IVF build on empty collection; exact remains available. Parameters are experimental starting points, not optimality claims.

### 9.3 K-Means++ initialization

Use seeded NumPy random generator. Choose first row uniformly. For each additional center compute/update each training row's minimum squared distance to selected centers, then sample proportional to that value. Euclidean uses squared Euclidean; spherical cosine uses squared L2 between unit vectors (2-2*cosine). Keep chosen row IDs distinct; if total weight is zero, choose lowest unused training-row ID deterministically. Use bounded block calculations and O(N) minimum-distance array.

### 9.4 Lloyd / spherical training

```text
centroids = kmeans_plus_plus(training_rows, C, seed)
repeat up to max_iterations:
    initialize counts and float64 sums for C clusters
    for training block:
        choose nearest centroid for every row
        accumulate sums and counts by cluster
    compute means for nonempty clusters
    for empty clusters:
        reseed from farthest-assigned distinct training rows
    if cosine:
        normalize centroid means; if mean is zero,
        reseed from a valid unit training row
    measure maximum centroid L2 shift
    stop if shift <= tolerance and no reseeding occurred
perform final assignment using final persisted centroids
```

Euclidean assignments minimize squared L2. For cosine, normalize each training/query row as needed, assign by maximum cosine/dot between unit vectors, and normalize centroid means. Use stable centroid-ID ties. Training uses all active rows initially; seeded sampled training is an optional optimization and must still assign every active row afterward. Duplicate vectors may produce unused clusters even after reseeding; allow empty final lists, do not fabricate membership. Convert final centroids to Float32 and use those exact stored values for final assignments and query scoring. For cosine use explicit norms to account for rounding; reject zero/nonfinite centroids.

Avoid allocating an N-by-C-by-D tensor. Compute bounded B-by-C score matrix with dot products and squared norms, clamp small negative squared L2 round-off, or use direct differences in smaller centroid blocks. Accumulate sums in Float64. Log iterations, objective, cluster sizes, reseeds and build duration.

### 9.5 Inverted list construction

1. Assign each active row to a final centroid, storing one cluster label per active row.
2. Count memberships, compute prefix sums offsets (uint64).
3. Allocate flat uint64 member array of size N.
4. Fill each list using cursor initialized from offsets. Use deterministic physical-row order.
5. Validate offsets monotonic, first zero, last N; each row active, unique, in range and assigned once.

### 9.6 IVF search

```text
score every centroid with the collection metric
select nprobe centroid IDs with stable tie order
for each selected inverted list, in bounded candidate blocks:
    skip ineligible members (optional filter)
    score original vectors with exact metric
    merge Top-K using public vector ID tie break
if coverage insufficient and expansion enabled:
    visit next closest unvisited centroids
return results; if guaranteed count needed, allow exact fallback
```

No duplicate membership; optionally deduplicate defensively in debug tests. Count unique scanned candidates, actual score computations and centroid operations. nprobe=nlist must reproduce exact search under identical stored vectors, score kernel, filters and tie rule.

Let N active rows, D dimensions, C clusters, P probes, T iterations and M actual candidates. Build assignment cost O(TNCD), plus K-Means++ O(NCD) and final assignment O(NCD); lists O(N+C). Search scoring O(CD+MD) plus centroid/Top-K selection; balanced case M approximately PN/C, but skewed clusters can approach N. IVF overhead O(CD+N+C). Training memory bounded by input blocks, B*C score workspace, centroid sums, labels and min-distance array, plus directory. ANN can be slower than exact for some datasets/parameters.

## 10. Index persistence and integrity

For IVF generation g, save index_header.json and three binary files using the common header format. Index header identifies collection UUID, g, source storage_generation/commit_sequence, metric, dimensions, nlist, seed, max_iterations, tolerance, actual iteration count, member_count and format_version. Binary file bodies:

| File | Body | Expected length |
|---|---|---|
| centroids.vf | C*D little-endian Float32 values | 64+4CD |
| cluster_offsets.vf | C+1 little-endian uint64 values | 64+8(C+1) |
| cluster_members.vf | N little-endian uint64 row IDs | 64+8N |

Build against a stable locked snapshot. Stage generation in temporary directory, write/sync all files, validate structure, rename generation into index directory, sync parent, and publish manifest referencing index only if source snapshot still matches. Data commit sequence stays unchanged. Never trust file timestamps for validity. Load checks all headers, exact sizes, identity, metric, dimensions, snapshot reference, finite centroids, nonzero cosine centroids, offsets and active unique memberships. No retraining is needed. Optionally add checksum in a future format. Missing/malformed index results in reported fallback, not silent ANN use.

## 11. Public interfaces and examples

Target SDK (signatures design-only):

```python
db = VectorForge.open("./vectorforge_data")
collection = db.create_collection(
    name="research_documents", dimensions=384, metric="cosine",
    embedding_model="all-MiniLM-L6-v2"
)
collection.insert(vector_id=10001, embedding=embedding,
                  payload="Actual document chunk text",
                  metadata={"document_id": "DOC001", "page": 12})
collection.bulk_insert(records)
collection.build_index(index_type="ivf", nlist=256, max_iterations=50)
results = collection.search(query_vector=query_embedding, top_k=10,
                            nprobe=8, include_payload=True, include_metadata=True)
record = collection.get(vector_id=10001)
collection.save("./backups/research_documents")
# Load into a different database, or a DB with no conflicting name/UUID.
restored = other_db.load_collection("./backups/research_documents")
db.close()
```

Database supports open, create_collection, get_collection, list_collections, load_collection, close/context manager. Collection supports insert, bulk_insert, get, count, build_index, search, search_with_stats, save, close. Delete/update/drop are later explicit features. get on unknown ID raises RecordNotFoundError. Insertion returns committed ID; bulk returns committed count; build returns IndexConfig/stats; save returns destination path. Public methods never expose writable memmap regions.

Internal BaseIndex interface: build(snapshot,config), iter_candidates(query,snapshot,params), save(destination), load(source,snapshot), stats(). Exact index enumerates active rows without training. QueryExecutor orchestrates candidates, exact rescoring, filters and results; algorithms may use metrics during candidate discovery. Future HNSW can supply internal scores to avoid redundant computation only if score contract is preserved.

CLI MVP: create, insert/import, build, search, stats, save, load. Use JSON/NPY input with NumPy allow_pickle=False, validated dimensions and IDs. SDK alone satisfies interface requirement; CLI adds reproducibility. API is optional and must not expose server filesystem paths to arbitrary callers.

## 12. Application architecture

```mermaid
flowchart TD
    DOC["Source PDF / DOCX / TXT"] --> EX["Text extraction"]
    EX --> CH["Chunking + source provenance"]
    CH --> EMB["Pretrained embedding model"]
    CH --> PAY["Payload text + metadata"]
    EMB --> VF["VectorForge collection"]
    PAY --> VF
    USER["Natural language query"] --> QE["Same compatible embedding model"]
    QE --> VF
    VF --> RES["Retrieved chunks + source metadata"]
    RES --> GEN["Optional context assembly / LLM"]
    GEN --> WORD["Optional generated DOCX with citations"]
```

Use deterministic chunking, e.g. 256 model tokens with 32-token overlap, respecting model token limit and recording actual boundaries. Record document ID, filename, version/content hash, chunk ID/number, page range or paragraph reference, offsets and embedding model revision. Generate IDs in application namespace or persist a mapping with collision checks; never reuse active IDs accidentally. Store exact original chunk text, not reconstructed embeddings. Batch embedding generation outside engine. Query using same model. Demo returns ranked relevant chunks and provenance, with latency and optional exact/IVF comparison. LLM/Word generation is optional and not needed for FR10; preserve citations, distinguish retrieved evidence from generated claims, keep private data local unless authorized.

## 13. Optional research extensions

| Extension | Design direction | Evidence required |
|---|---|---|
| LSH | Seeded random hyperplanes, bit signatures, multiple hash tables, union candidates, exact reranking (cosine) | Recall/latency vs IVF and bucket footprint |
| HNSW | Random hierarchical levels, bounded adjacency, greedy upper navigation, bounded best-first level-0 search, efConstruction/efSearch and M | Build/memory/recall sweeps and graph validation |
| Cluster-contiguous storage | Rewrite cluster groups into new generation or auxiliary read-optimized copies | Random vs contiguous I/O, extra storage/rebuild cost |
| Quantization | Scalar INT8 then optional PQ with independently trained subspace codebooks | Compression ratio, recall and scoring cost |
| Buffer pool | Custom bounded cache and LRU/FIFO/Clock policies | Compare against memmap/OS cache; don't assume better |
| Parallelism | Independent queries or disjoint candidate blocks; deterministic merge | QPS, p95 and thread/memory usage |
| Adaptive planner | Measured cost model using N, candidate count, filter selectivity and current index | Crossover point on held-out workloads |
| C++ | Replace measured hotspot via pybind11 while preserving semantics | Before/after on same datasets, build and transfer overhead |

## 14. Source tree and ordered delivery

```text
VectorForge/
  AGENTS.md
  DESIGN.md
  IMPLEMENTATION_PLAN.md
  PROGRESS.md
  README.md
  pyproject.toml
  vectorforge/
    __init__.py
    database.py
    collection.py
    core/{enums,models,exceptions,config,validator}.py
    catalog/{catalog_manager,manifest_manager}.py
    storage/{base_store,binary_file,file_header,record_codec,
             vector_store,payload_store,metadata_store,record_directory,bulk_writer}.py
    memory/{memory_mapper,block_reader}.py
    consistency/{commit_manager,recovery_manager,deletion_manager,compaction_manager}.py
    computation/{cosine,euclidean,dot_product,normalization,topk}.py
    indexes/{base_index,brute_force,index_registry,index_serializer}.py
    indexes/ivf/{kmeans,centroids,inverted_lists,ivf_index}.py
    query/{query_planner,query_executor,candidate_manager,metadata_filter,result_builder}.py
  applications/document_intelligence/
  cli/
  api/
  tests/
  benchmarks/
  examples/
  docs/
```

Create modules only as phases require them; no empty scaffolding for all optional features. Braces above represent multiple files, not literal path names.

| Phase | Implement in dependency order | Gate |
|---|---|---|
| 1 | Enums, models, exceptions, config, validator, tests | Valid data contracts |
| 2 | BinaryFile, header codec, directory codec | Golden-format byte round trips |
| 3 | Vector/payload/metadata stores, directory, block reader | Fetch all fields by ID |
| 4 | Catalog, database, collection | Isolated collections |
| 5 | Manifest, commit/recovery, bulk insertion | Crash-boundary tests |
| 6 | Three metrics, normalization, Top-K | Reference equivalence |
| 7 | Exact scan, query executor, result builder | Correct exact rankings |
| 8 | K-Means++, clustering, inverted lists, IVF | Exhaustive probes equal exact |
| 9 | Index registry/serialization/load, consistent save/load | Reload without training |
| 10 | Optional LSH/HNSW | Comparative tests |
| 11 | Optional lifecycle, filtering, optimization | Correctness + measured gains |
| 12 | SDK stabilization, CLI, document demo | End-to-end retrieval |
| 13 | Final benchmarking, documentation, video | FR coverage and reproducibility |

Testing starts in Phase 1. Implement mandatory demo/benchmarks promptly after Phase 9 rather than delaying them for phases 10 and 11. Detailed tasks and progress belong in the separate IMPLEMENTATION_PLAN.md and PROGRESS.md.

## 15. Phase 1 implementation-ready contract

Scope only core foundation; no file persistence, index, web server or external DB.

| File | Responsibility |
|---|---|
| core/enums.py | String enums with canonical values |
| core/models.py | Data models in section 4; no storage imports |
| core/exceptions.py | Domain exceptions |
| core/config.py | EngineConfig, defaults, load/validate configuration |
| core/validator.py | validate_schema, validate_record, validate_query, validate_metadata and validate_batch |
| tests/test_core.py | Unit tests for the above |

EngineConfig baseline: data_root pathlib.Path, block_rows=4096, max_payload_bytes=1048576, max_metadata_bytes=1048576, default_top_k=10; all limits positive integers. Explicit config object overrides defaults. Optional JSON file overrides defaults before explicit overrides; reject unknown keys, invalid fields and unsupported setting values. No I/O side effects during model construction. Directory uniqueness for persisted IDs is performed later; validator can accept a current-ID set or callback from the collection.

Define data models and validation functions so conversion returns validated/canonical copies. Reject invalid UUID/schema/timestamps, dimensions and metric, missing vectors, unsafe values, invalid JSON, oversized content, invalid K, duplicate batch IDs. Keep index-specific parameter validation in index build with shared basic type checks.

Acceptance:
- Import package in clean venv, unit tests run with pytest.
- All three metric enums, valid Float32 record and collection schema, optional payload/metadata round trips at logical level.
- Negative/overflow/bool IDs, shape mismatch, NaN/Inf/overflow, cosine zero, invalid K and metadata all rejected deterministically.
- Demonstrate actual chunk text retained in the logical record.
- Measure Python list vs NumPy Float32/Float64 representation on seeded 128-dimensional datasets; report payload bytes and actual memory separately.
- Document choices and review student understanding before proceeding. No implementation completion is claimed by this document.

## 16. Testing strategy

| Area | Required tests |
|---|---|
| Core | IDs, dimensions, dtype, model compatibility metadata, zero-norm, finite values, payload/JSON limits |
| Binary | Header/entry golden bytes, endianness, reserved bits, bad magic/version, truncated files, offsets/bounds, multibyte UTF-8 |
| Storage | Empty files, bulk insertion, random get, reload, absent vs empty fields, duplicates, collection separation |
| Recovery | Inject failure after each append, sync and manifest boundary; expected committed state and stale index handling |
| Numerical | Hand-calculated metrics including negatives/zeros, high/low magnitudes, squared-vs-actual Euclidean |
| Top-K | Independent sort oracle, equal scores, ties across blocks, K=1, K>N, empty, sparse IDs |
| IVF | Seed repeatability, empty/duplicate clusters, cosine normalization, valid assignments, nprobe bounds, nprobe=nlist matches exact |
| Persistence | Build/save/load without retraining; generation mismatch, corrupt index fallback, committed storage corruption rejection |
| Integration | SDK/CLI scenario: create, bulk insert real chunks, build, search, reopen, verify results |
| Scale | 1K/10K/100K vectors and memory blocks; optional million-vector run |

Use isolated tmp_path, deterministic seeds, injected I/O failures and subprocess termination tests where practical. For exact correctness compute independent small fixtures, not a shared function as both oracle and implementation. Tests must be actually executed before marking progress.

## 17. Benchmark and experimental design

### 17.1 Datasets and configurations

Mandatory matrix: N=1,000; 10,000; 100,000, D=128, seeded Float32 data. Use both unstructured and clustered synthetic datasets when practical; add real text embeddings (e.g. D=384) and 1M as stretch. Queries independent of indexed data; default 100 queries, K=10, repeated trials with warmups. Save seeds, generation process, hardware, OS, Python/NumPy versions, BLAS and thread counts, metric, block size, nlist/nprobe and index config. Sweep nlist 16/32/64/128/256 where valid, nprobe 1/2/4/8/16/all bounded by nlist, K 1/5/10/50/100; vary one parameter or explicitly record factorial design.

### 17.2 Metrics

- Recall@K = size of intersection of exact and ANN public ID sets / K, for queries with at least K eligible exact neighbors. Exclude/label fewer-eligible cases or report separate normalized-by-eligible recall; never mix denominators silently.
- Mean/p50/p95/p99 query latency using monotonic high-resolution timing. Measure vector search separately from embedding generation, generation and network.
- Speedup = mean exact latency / mean ANN latency on identical queries/configuration.
- Index build time includes training, assignments and list creation; report serialization separately or explicitly include it for both comparisons.
- Logical vector/index bytes, process RSS baseline and peak/delta, persisted bytes and temporary build memory. Avoid conflating virtual mappings with RSS.
- Candidate counts, centroid/distance computations, throughput (QPS under specified concurrency), fallback frequency, and optional OS I/O counters.

Compare ANN against the optimized block-based exact implementation, not deliberately slow scalar loops. Use warmups, repeated runs, controlled threads, consistent dataset/queries and cache conditions; label cold-cache measurements only if actually controlled. Retain raw per-query results and summary CSV/JSON. Plot recall vs latency, latency vs N, index build time, memory and speedup at comparable recall. No pre-filled or invented performance numbers.

## 18. Complexity summary

| Operation | Time | Additional storage / RAM |
|---|---|---|
| ID lookup | Expected O(1) | O(E) directory state at open, O(active IDs) mapping |
| Insert batch B | O(BD + payload bytes + metadata bytes), excluding sync latency | Batch buffers, append records |
| Open | O(E) directory validation; optional O(N) index validation | Directory and loaded index |
| Exact search | O(ND) score work + Top-K | Block working space O(BD+B+K) |
| IVF build | O(TNCD + NCD) | O(N+C+CD+BC) training state, excluding input |
| IVF search | O(CD+MD) scoring + selection | O(C+BD+B+K) working buffers |
| IVF persistent state | — | O(CD+C+N) |
| Payload fetch | O(payload bytes) | Requested payload bytes |
| Compaction (optional) | O(live data bytes) | New generation until old retired |

E=committed directory entries; B=block or batch size as indicated; N=active records; D=dimension; C=clusters; T=iterations; M=actual candidates. Costs exclude filesystem latency, OS caching and Python overhead; measure those separately.

## 19. Limitations and design decisions

- v1 intentionally serializes collection operations; no multi-writer or distributed performance claims.
- The in-memory ID directory scales linearly; consider compact/mapped directories only after measurement.
- Append-only format may overgrow until compaction; fsync overhead favors bulk commits.
- Optional chunk text and metadata occupy disk independent of vector memory. Metadata filtering is initially not indexed.
- IVF quality depends on cluster geometry, metric, data distribution and nprobe; exact fallback may reduce speedup.
- V1 structural checks are not cryptographic integrity checks; arbitrary corruption may go undetected without future checksums.
- Header/flag layouts, default buffer sizes, locking and durability protocol, initial numerical precision and API stats contract are concrete engineering refinements selected for this design. Validate them with implementation and tests; they are not independently measured optimal choices.
- The student must justify each decision and follow AGENTS.md's approval and academic AI-use rules. This is a design specification, not a finished or verified database.

## 20. Release acceptance checklist

- FR1–FR10 demonstrated with tests or reproducible commands.
- Exact metrics and Top-K independently correct; IVF implemented from scratch.
- Payload and metadata retrieved from persistent custom storage.
- Save/load valid index without rebuilding; recovery tests documented.
- Benchmark results at 1K/10K/100K, D>=128, parameter sweeps and honest plots.
- Practical semantic search demo, source provenance and optional document generation.
- README installation and examples; DESIGN and implementation progress current.
- Public repository contains no private documents, keys or large generated datasets.
- Accessible demo video <=10 minutes linked in README.
- Student can explain implementation, algorithm trade-offs and limitations.

