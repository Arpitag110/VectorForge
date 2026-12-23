# VectorForge — Implementation Plan

**Version:** 1.0  
**Date:** 23 December 2026  
**Project:** ACM Student Chapter, IIT Roorkee — Vector Search Engine from Scratch  
**Status:** Planned work; no implementation or test status is implied.

## 1. Purpose and governing documents

This is the execution roadmap for VectorForge, an independent embedded, persistent vector search engine, using Python 3.12+ and NumPy. It translates the technical decisions in DESIGN.md v1.0 into dependency-ordered, testable development tasks.

- **AGENTS.md:** repository-wide development, dependency and academic AI-use rules.
- **DESIGN.md:** authoritative technical contracts, algorithms, binary formats and architecture.
- **IMPLEMENTATION_PLAN.md:** this file; execution order, task IDs, acceptance evidence and release gates.
- **PROGRESS.md:** actual task status, test commands/results, decisions and next actions; populate only from verified work.

The earlier C++-first proposal and 115-module inventory are historical references, not mandatory work. If this roadmap appears inconsistent with the approved design, stop and review the conflict before changing architecture.

The student independently implements and understands the core. Codex can assist with design, pseudocode, debugging, testing and review; confirm organizer permission before generating implementation code for submission. Develop one approved task or small dependency-coherent group at a time.

## 2. Development strategy and priorities

### 2.1 Product to deliver

A user can create a collection, bulk insert numerical embeddings with IDs and optional actual chunk text and metadata, build an IVF index, retrieve Top-K results using exact or approximate search, restart/reload without losing committed data, and benchmark results against exact ground truth.

The mandatory critical path is:

```mermaid
flowchart TD
    P1["P01 Core foundation"] --> P2["P02 Binary I/O and codecs"]
    P2 --> P3["P03 Physical storage"]
    P3 --> P4["P04 Collections and catalog"]
    P4 --> P5["P05 Durable commits and recovery"]
    P5 --> P6["P06 Metrics and Top-K"]
    P6 --> P7["P07 Exact search"]
    P7 --> P8["P08 IVF"]
    P8 --> P9["P09 Index persistence"]
    P9 --> P12["P12 SDK, CLI and document demo"]
    P12 --> P13["P13 Benchmark and submission"]
    P9 -.-> P10["P10 Optional LSH and HNSW"]
    P9 -.-> P11["P11 Optional database features"]
    P10 -.-> P13
    P11 -.-> P13
```

P10 and P11 keep the numbering in DESIGN.md but are **not blocking dependencies of P12 or P13**. Complete all mandatory FRs before undertaking optional research work. Start unit tests and microbenchmarks immediately; run initial exact/IVF comparisons as soon as P08 works.

### 2.2 Priority labels and status

- **M:** mandatory competition deliverable or necessary dependency.
- **B:** baseline architectural enhancement committed in DESIGN.md (even if not explicitly mandatory in the brief).
- **S:** stretch feature; implement only with spare time and separate approval.
- Every task below starts as **planned/unverified** until the actual repository is inspected.
- In PROGRESS.md track: NOT_STARTED, DESIGN_REVIEW, APPROVED, IN_PROGRESS, BLOCKED, TESTED, DONE, DEFERRED. DONE requires evidence and the gate; DEFERRED is only for optional work.

### 2.3 Technology boundary

Core: Python, NumPy, pathlib, dataclasses, typing, enum, struct, json, os/io, threading and mmap. Use pytest for tests. Use psutil and Matplotlib for benchmark measurements and plots. Optional application dependencies are separate extras. Do not use external databases for core storage, prebuilt nearest-neighbor libraries or clustering implementations. C++/pybind11 is an optional measured optimization, not a starting requirement.

### 2.4 Per-task execution protocol

1. Read AGENTS.md, DESIGN.md, this plan and PROGRESS.md; inspect current source/tests and dependencies.
2. Identify the task ID, scope, affected interfaces and applicable format or algorithm contracts.
3. Present implementation approach, invariants, pseudocode, failure handling and tests; obtain approval for new scope.
4. Student implements, with AI assistance only as authorized by the organizers.
5. Run focused tests first, then relevant regression suite. Add measurement if performance sensitive.
6. Review code independently, record actual evidence and update PROGRESS.md. Do not invent test results or automatically commit/push.
7. Proceed only when the dependent task's gate is satisfied.

## 3. Milestones and proposed calendar

The original competition schedule is 18 December–20 January. As of 23 December, repository implementation status has not been established. The following is a proposed compressed schedule, not a commitment or verified progress; adjust based on student availability and evidence.

| Window | Target milestone | Scope |
|---|---|---|
| 23–24 Dec | M1: Start project | P01; begin P02 |
| 25–28 Dec | M2: Persistent storage | P02–P05, use insertion-only append layout |
| 29–30 Dec | M3: Exact retrieval | P06–P07; benchmark exact baseline |
| 31 Dec–3 Jan | M4: First ANN | P08; initial IVF sweeps |
| 4–7 Jan | M5: Usable persisted engine | P09 and P12; practical retrieval demo |
| 8–14 Jan | M6: Experimental evidence | P13 benchmark matrix, plots; optional P10/P11 only if on track |
| 15–20 Jan | M7: Submission | Regression, explanation, documentation, video, public repository |

If storage or recovery work is delayed, prioritize a correct append-only single-process baseline; defer all optional advanced storage/cache/WAL work. If IVF build is slow, first profile and use bounded numeric operations or approved sampled training; never substitute an existing clustering library. Reserve the final six days for tests and submission. Do not sacrifice evidence for a larger feature list.

## 4. P01 — Core foundation (M/B)

**Goal:** establish importable Python project, canonical record and query data models, validation and configuration.  
**Design references:** DESIGN.md sections 2, 4, 15, 16.  
**Prerequisites:** local repository or new empty project, Python 3.12+ and student approval of the design.

### 4.1 Initial setup

Start only with this source tree, preserving existing files if any.

```text
VectorForge/
  AGENTS.md
  DESIGN.md
  IMPLEMENTATION_PLAN.md
  PROGRESS.md
  README.md
  pyproject.toml
  .gitignore
  vectorforge/
    __init__.py
    core/
      __init__.py
      enums.py
      models.py
      exceptions.py
      config.py
      validator.py
  tests/
    test_core.py
  benchmarks/
    vector_representation.py
  docs/
    decisions/
```

For Windows PowerShell, from the chosen repository root:

```powershell
python --version
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
python -m pytest -q
```

For Linux/WSL2:

```bash
python3 --version
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
python -m pytest -q
```

Run editable install only after pyproject.toml defines a build system, package discovery, Python requirement, NumPy dependency and dev extra including pytest. Use interpreter-qualified pip. Configure .gitignore for venv, bytecode, test caches, datasets, collection data and generated private artifacts. Do not create every future module now.

### 4.2 Ordered tasks

| ID / priority | Module / file | Dependencies | Implementation approach | Acceptance evidence |
|---|---|---|---|---|
| P01-T01 M | Project setup / pyproject.toml | None | Create package, define NumPy and pytest dev extra, minimal README and ignore rules | Clean venv install; import vectorforge |
| P01-T02 M | core/enums.py | T01 | Define stable string enums for metric, dtype, index and storage; optional values do not imply support | All canonical values, invalid enum tests |
| P01-T03 M | core/models.py | T02 | Define CollectionSchema, VectorRecord, RecordLocation, SearchQuery, SearchResult, SearchStats, IndexConfig, CollectionManifest, Snapshot as specified; no storage imports; use explicit ndarray equality in tests | Valid models, optional text and metadata retained, independent arrays |
| P01-T04 M | core/exceptions.py | T01 | Domain exception hierarchy and explicit failure categories from DESIGN.md 4.4 | Inheritance and meaningful messages |
| P01-T05 B | core/config.py | T02–T04 | EngineConfig defaults, JSON loader, explicit overrides, reject unknown keys and invalid limits; no disk creation in constructor | Defaults, precedence, malformed JSON, invalid limits |
| P01-T06 M | core/validator.py: schema | T02–T05 | Validate UUID, name, positive dimensions, supported metric, Float32 format, optional model provenance and schema version | Invalid names, dimensions, metrics, types, timestamps |
| P01-T07 M | core/validator.py: vector/record | T06 | Validate ID range, 1D real numeric data, finite Float32 conversion, norm rules, optional UTF-8 payload and strict JSON object; defensive copy | Boundary ID tests, no caller mutation, NaN/Inf/overflow, cosine-zero, absent/empty fields |
| P01-T08 M | core/validator.py: query/batch | T07 | Validate positive K, inclusion flags, compatible query embedding, duplicate batch IDs; optionally accept current-ID lookup from future collection | Reject batch duplicates and bad K without persistence |
| P01-T09 M | tests/test_core.py | T02–T08 | Consolidate independent fixtures and boundary cases; run regression | All tests executed; record results |
| P01-T10 B | benchmarks/vector_representation.py | T01,T03 | Compare list, Float64, Float32 on seeded 128D datasets; record logical bytes, measured memory and access timings | Raw results and decision note; no invented figures |
| P01-T11 B | Documentation review | T09–T10 | Document choices, confirm student understanding, update progress | Phase review approved |

### 4.3 Detailed first coding step (P01-T01/T02)

Before creating any persistent files, set up a clean local package. Define DistanceMetric values exactly `cosine`, `euclidean`, `dot_product`; DataType `float32`; IndexType `brute_force`, `ivf`, `lsh`, `hnsw`; StorageType `contiguous` plus future/reference alternatives from DESIGN.md. Use Python string enums. Include a simple import test. Do not create a database controller or a fake collection at this point.

Then implement models: schema immutable with UUID, name, dimensions, metric, dtype, optional embedding model/revision, creation timestamp, schema version; record contains integer ID, ndarray, payload and metadata. Location uses row + byte offsets and flags, not public ID as physical index. Manifest has committed counts, sequence and generation. No normalization of stored embeddings unless explicitly part of a computation/index path; preserve original Float32 values.

Validator returns a validated canonical record copy. Keep model construction and validation responsibilities explicit to avoid mutable-state side effects. SearchResult rank is 1-based; search scores will use actual Euclidean distance or higher-is-better similarity. Config defaults: block_rows=4096, default_top_k=10, max_payload_bytes=max_metadata_bytes=1048576, data_root Path. Use validated defaults, JSON config then explicit overrides.

### 4.4 Required tests

| Test ID | Scenario | Expected |
|---|---|---|
| P01-UT01 | Import package and enums | Stable canonical values |
| P01-UT02 | 128D and 384D valid schemas | Valid independent schemas |
| P01-UT03 | Dimensions 0, -1, bool, noninteger | ValidationError |
| P01-UT04 | ID 0 and 2**64-1; -1, 2**64, bool | Accept boundaries; reject invalid |
| P01-UT05 | Wrong length, 2-D, complex, bool vector, text values | Reject |
| P01-UT06 | NaN, Inf, overflow on Float32 conversion | Reject |
| P01-UT07 | All-zero vs nonzero cosine inputs | Reject zero only for cosine |
| P01-UT08 | Zero under Euclidean and dot product | Accept |
| P01-UT09 | Valid Unicode payload; None vs empty | Preserve exact text and distinctions |
| P01-UT10 | JSON metadata nested values, nonfinite, non-string keys | Accept strict JSON; reject invalid |
| P01-UT11 | Payload/metadata byte limit with multibyte UTF-8 | Enforce bytes, not characters |
| P01-UT12 | Duplicate IDs in one batch and callback active-ID conflict | Reject whole batch |
| P01-UT13 | K=1, K=0, negative, bool, float | Accept positive integer only |
| P01-UT14 | Config file and explicit override | Correct precedence; reject unknown keys |
| P01-UT15 | Input ndarray mutated after canonicalization | Validated record unaffected |

**Gate P01:** install/import, focused and full tests, measured representation experiment, no storage or search implementation; student able to explain Float32 representation, ID vs row, collection compatibility and payload separation.

## 5. P02 — Binary storage foundation (B)

**Goal:** reusable binary reader/writer and portable, validated file formats.  
**Design references:** sections 5.2–5.6. **Prerequisite:** P01.

| ID | Module | Depends | Approach | Evidence |
|---|---|---|---|---|
| P02-T01 | storage/binary_file.py | P01 | Context-managed open/create, exact offset reads/writes, append, size, truncate, flush+fsync; handle short reads/writes, interrupted operations | Read/write offsets, zero-length, short-read errors, resource closure |
| P02-T02 | storage/file_header.py | T01 | Encode/decode common 64-byte header with little-endian struct; immutable identity, kind/version/dimension/element size/generation/UUID | Golden byte fixture, struct size and bad magic/version/kind/reserved tests |
| P02-T03 | storage/record_codec.py | T02 | Encode/decode 64-byte directory entries, exact uint64 bounds, flags and reserved bytes | Independent byte fixture, round trip and invalid flags |
| P02-T04 | Binary corruption tests | T01–T03 | Truncated headers/entries, incorrect identity, offset arithmetic overflow and malformed files | Tests fail safely, no reset or data loss |
| P02-T05 | I/O microbenchmark | T01 | Compare repeated record reads/writes vs contiguous batched I/O | Measured timing and byte counts |

Use DESIGN.md's exact header struct `<8sHHIIIQ16s16s`, magic and file-kind numbers, and directory struct `<QQQQQQI12s`. Do not introduce mutable committed counts in headers. Preserve endian correctness; no pickle or native Python object dumps.

**Gate P02:** exact 64-byte formats, round-trip bytes plus independent golden fixture, malformed input rejected, operation errors propagated.

## 6. P03 — Physical storage engine (M/B)

**Goal:** store numerical vectors, variable payload text and metadata independently, connect them with a directory, access committed bounds efficiently.  
**Design references:** sections 5 and 7. **Prerequisite:** P02.

| ID | Module | Depends | Approach | Evidence |
|---|---|---|---|---|
| P03-T01 | storage/base_store.py | P02 | Define cohesive internal lifecycle/exact read/append contracts, no ANN dependencies | Interface tests |
| P03-T02 | storage/vector_store.py | T01 | Write packed little-endian Float32 rows after header, compute offset 64+4Dr | Known byte offsets, random row read, empty store |
| P03-T03 | storage/payload_store.py | T01 | Append UTF-8 bytes; return absolute offset + length; absent vs empty distinction through directory flags | Unicode exact read and bound errors |
| P03-T04 | storage/metadata_store.py | T01 | Append strict UTF-8 JSON object; bounded reads and strict decoding | Nested round trip; invalid JSON and nonfinite rejection |
| P03-T05 | storage/record_directory.py | T02–T04 | Append fixed entries, reconstruct committed ID mapping and active row visibility; validate bounds and ownership | O(1) expected lookup; duplicate/live-row conflicts; reopen |
| P03-T06 | memory/memory_mapper.py | T02,T05 | Read-only memmap only committed N rows; empty special case; mapping lifecycle | Uncommitted tails invisible; close/refresh tests |
| P03-T07 | memory/block_reader.py | T06 | Bounded contiguous blocks and bounded candidate gathers; enforce active row visibility | No omitted/duplicate rows; final short block |
| P03-T08 | Storage integration fixtures | T02–T07 | Append fixtures under explicit test-owned committed lengths and directory entries | ID -> embedding + exact chunk + metadata |
| P03-T09 | Storage benchmark | T07 | Measure bulk vs small reads, file bytes and memmap resident memory | Recorded sizes/timings |

No public durable insertion yet: internal append operations in tests are not committed database writes. Do not expose mutable memmap views to callers.

**Gate P03:** consistent four-file record association; offsets verified for multibyte text and nonsequential IDs; block access handles empty and large datasets; file layout follows design.

## 7. P04 — Database, collection and catalog management (M/B)

**Goal:** logical collections with immutable schema, isolated physical directories and explicit lifetime.  
**Design references:** sections 4, 5, 6.1–6.2, 11. **Prerequisite:** P03.

| ID | Module | Depends | Approach | Evidence |
|---|---|---|---|---|
| P04-T01 | catalog/catalog_manager.py | P03 | Validate catalog JSON, name-to-UUID mapping; stage collection and publish catalog last; immutable schema | Duplicate name, invalid path and orphan tests |
| P04-T02 | catalog/manifest_manager.py (initial) | T01 | Read/validate empty manifest and implement atomic JSON publication primitive used by creation | Initial counts, malformed manifest, temp file replacement |
| P04-T03 | database.py | T01,T02 | open/create/get/list/close/context manager; root ownership guard on supported platform; catalog lock | Independent DBs, exclusive ownership, duplicate names |
| P04-T04 | collection.py | T02,T03 | Load schema, manifest and directory view; collection RLock; get/count/close skeleton | Empty collection, isolated schemas, unknown ID error |
| P04-T05 | Catalog/collection integration | T01–T04 | Test create/reopen, catalog identity mismatch, missing committed files, staged creation failure | Persisted schema and safe errors |

Use UUID-based directories, not user-derived filenames. P04 creation must use a coherent atomic publication primitive; do not wait until P05 to make catalog writes safe. Only expose public write methods after P05 implements commit coordination.

**Gate P04:** two collections of different dimensions coexist and reopen; exclusive ownership tested on reference OS; schema immutable; corrupt catalog reported.

## 8. P05 — Durable writes, bulk insertion and recovery (M/B)

**Goal:** public insertion, atomic batch visibility and clean restart after interrupted append.  
**Design references:** sections 5.6 and 6. **Prerequisite:** P04.

| ID | Module | Depends | Approach | Evidence |
|---|---|---|---|---|
| P05-T01 | Manifest validation/publication | P04 | Validate committed row/entry counts and byte lengths; temp same-dir write, fsync, replace, parent sync | Invalid counters, durable publication on reference OS |
| P05-T02 | consistency/commit_manager.py | T01 | Lock collection, validate whole batch, append immutable data, append entries, sync, publish new manifest, refresh state | No partial visibility; sequence increments |
| P05-T03 | storage/bulk_writer.py | T02 | Encode/write bounded groups under one commit; reject duplicate IDs before append | Single vs bulk identical fields |
| P05-T04 | collection.py insert/bulk_insert/get | T02,T03 | Delegate writes exclusively to coordinator; return IDs/count only after commit | Read-after-write; reopen; duplicate active ID |
| P05-T05 | consistency/recovery_manager.py | T01,T02 | Validate committed bounds/headers; discard uncommitted tails only under exclusive access; rebuild directory; distinguish fatal storage corruption | Recovery after every append boundary |
| P05-T06 | Fault injection | T05 | Inject failure before/after sync, before replace, uncertain replace, after publication before ack; subprocess interruption where practical | Old or new valid state; never mixed |
| P05-T07 | Memory mapping lifecycle | T02–T05 | Close/reopen mappings under exclusive lock after commit; no stale state escape | Read-after-growth, repeated close/reopen |
| P05-T08 | Bulk/storage benchmark | T04 | Measure commit latency, batch size effects, throughput and disk usage | Reproducible comparison |

Detailed failure matrix: crash before any append -> old manifest; crash during vector/payload/metadata/directory write -> old committed prefixes; pre-publication sync failure -> recover old state when definite; uncertain publication -> reopen authoritative manifest, report CommitUncertainError; after durable publication before acknowledgment -> new state visible, reconcile IDs. Do not blindly retry uncertain writes. Reference Linux/WSL2 durability only; record any weaker platform semantics.

**Gate P05:** durable multi-collection insertion, batch all-or-nothing, restart returns original embeddings/text/metadata, corruption and failures tested. No full ACID claim.

## 9. P06 — Similarity computation and Top-K (M)

**Goal:** independent numerical reference and efficient block kernels.  
**Design references:** section 7. **Prerequisite:** P05 (can prototype pure kernels earlier, but do not skip storage gates).

| ID | Module | Depends | Approach | Evidence |
|---|---|---|---|---|
| P06-T01 | computation/dot_product.py | P01 | Scalar reference; block dot with explicit arithmetic and Float64 accumulation | Hand-calculated positive/negative/zero |
| P06-T02 | computation/euclidean.py | T01 | Sum squared differences, rank squared distance where useful, sqrt result | 3-4-5 fixture; actual distance returned |
| P06-T03 | computation/normalization.py | T01 | Norm computation in Float64, zero-norm checks, bounded normalization | Unit length, tiny and large finite values |
| P06-T04 | computation/cosine.py | T01,T03 | Dot divided by norms, round-off clamp | Identical, orthogonal, opposite, zero handling |
| P06-T05 | computation/topk.py | T01–T04 | Full-sort oracle; bounded heap or partition with boundary tie correction; deterministic ID order | Ties across blocks, K>N, K=1, negative scores |
| P06-T06 | Kernel tests | T01–T05 | Compare optimized kernels vs scalar references; dtype and precision tests | Independently calculated expected scores |
| P06-T07 | Microbenchmark | T06 | Measure scalar vs vectorized, block size and optional heap/partition variants | Fair timings and error comparison |

Ranking invariants: higher cosine/dot is better, lower Euclidean is better; ascending vector ID resolves equal scores. Never normalize dot product vectors. All kernels operate on bounded blocks; score precision must be consistent between exact and ANN reranking.

**Gate P06:** exact mathematical fixtures correct, optimized Top-K matches independent ordering, bounded block memory and reproducible microbenchmark.

## 10. P07 — Exact search and query engine (M)

**Goal:** complete exact storage-to-search-to-result path and benchmark ground truth.  
**Design references:** section 8 and 11. **Prerequisite:** P06.

| ID | Module | Depends | Approach | Evidence |
|---|---|---|---|---|
| P07-T01 | indexes/base_index.py | P03,P06 | Contract for build, candidate iteration, persistence and stats; snapshot identity | No storage duplication |
| P07-T02 | indexes/brute_force.py | T01 | Enumerate committed active rows in bounded blocks; no training | Complete candidate coverage |
| P07-T03 | query/candidate_manager.py | T02 | Stream candidate blocks, ID resolution and eligibility | No duplicate/inactive candidates |
| P07-T04 | query/query_planner.py | T01,T02 | Initially exact by default; route unsupported requested features explicitly | Correct planner reason |
| P07-T05 | query/query_executor.py | T03,T04 | Validate query, lock snapshot, compute scores, merge global Top-K | Exact reference IDs and scores |
| P07-T06 | query/result_builder.py | T05 | Map row to public ID; fetch only requested payload and metadata; assign rank | Exact retrieved chunk and metadata, flags honored |
| P07-T07 | collection.py search/search_with_stats | T05,T06 | Expose public SDK methods and stats | End-to-end integration |
| P07-T08 | Exact benchmark / ground truth | T07 | Generate seeded N=1K/10K/100K, D=128 and independent query inputs; capture optimized exact results | Runnable baseline and raw results |

Required tests: empty collection, all three metrics, sparse IDs, tied scores, K exceeding count, boundary blocks, text retrieval, payload exclusion, reopen identical results. If metadata filtering is not implemented, reject filter requests with UnsupportedFeatureError rather than ignore them.

**Gate P07:** FR1–FR3 and FR5 demonstrated end-to-end; optimized exact search is trusted baseline for ANN.

## 11. P08 — IVF and custom K-Means (M)

**Goal:** independently implement and validate ANN.  
**Design references:** section 9. **Prerequisite:** P07.

| ID | Module | Depends | Approach | Evidence |
|---|---|---|---|---|
| P08-T01 | indexes/ivf/kmeans.py initialization | P06,P07 | Seeded random selection and custom K-Means++ weighted sampling; deterministic fallback when weights zero | Repeated seed, duplicate points, no duplicate chosen rows |
| P08-T02 | kmeans.py Lloyd training | T01 | Block nearest-centroid assignment, sums/counts, mean recalculation, tolerance and iteration cap; empty-cluster reseed | Tiny known clusters, finite centers, converged objective |
| P08-T03 | centroids.py spherical K-Means | T02 | Normalize cosine input/means with explicit norms; handle zero mean and empty clusters | Unit-like centroid norms, opposing vectors |
| P08-T04 | Final centroid assignment | T02,T03 | Persist canonical Float32 center values; assign every active row using those values | Stable centroid-ID tie, every active row assigned |
| P08-T05 | inverted_lists.py | T04 | Build counts, prefix offsets and flat uint64 member rows; validate uniqueness and active set | Offsets monotonic, last N, complete membership |
| P08-T06 | ivf_index.py candidate discovery | T05 | Select nearest nprobe centroids, stream eligible row blocks, rerank original embeddings | Correct candidate sets; no invented scores |
| P08-T07 | Planner integration | T06 | IVF for compatible metric/current data; explicit exact fallback on dot product; nlist/nprobe validation | Actual index/reason stats |
| P08-T08 | collection.py build_index | T07 | Build under stable collection snapshot; initially in-memory index until P09, invalidate on commits | Build + search; stale exact fallback |
| P08-T09 | IVF correctness suite | T01–T08 | Exhaustive probing vs exact, different seeds, empty collection, degenerate clusters, K boundaries | nprobe=nlist matches exact IDs/scores |
| P08-T10 | Initial ANN experiments | T09 | Sweep cluster/probe counts at fixed K; log training time, candidate counts, recall and latency | Real measurements and tuning note |

K-Means must be independently implemented; no library clustering. Default C near sqrt(N), P=min(8,C), max_iter=50, tolerance=1e-4, seed=42. Euclidean standard K-Means, cosine spherical K-Means. Avoid materializing N*C*D temporary arrays; bound B*C work. A poorly clustered synthetic dataset may show weak ANN gains; document it rather than hiding it.

**Gate P08:** end-to-end exact and approximate search, exhaustive IVF parity, explicit stale/dot fallback, initial recall/latency measurements. FR4 and FR6 algorithmic work satisfied.

## 12. P09 — Persistent index, save/load and integrity (M)

**Goal:** restore valid trained index without rebuilding, and expose consistent collection backups.  
**Design references:** sections 6.6 and 10. **Prerequisite:** P08.

| ID | Module | Depends | Approach | Evidence |
|---|---|---|---|---|
| P09-T01 | indexes/index_registry.py | P08 | Track metric, format, storage generation and commit; reject ineligible index | Old index never silently searched |
| P09-T02 | indexes/index_serializer.py save | T01,P02 | Common binary headers, centroids/offsets/members, index JSON; stage/sync/validate/rename | Exact lengths and identity |
| P09-T03 | index_serializer.py load | T02 | Validate all headers, centroid norms, offsets, active memberships, source snapshot | Restored search identical before/after |
| P09-T04 | Manifest index publication | T01–T03,P05 | Publish only fully saved current index; increment index generation, not data commit | Build interruption; old valid or exact |
| P09-T05 | collection save | T04 | Copy committed prefixes, immutable schema, manifest and valid index into staged destination | Valid backup; no uncommitted bytes |
| P09-T06 | database load_collection | T05 | Validate snapshot, reject UUID/name conflicts, catalog publish last; no retraining | Load in independent database |
| P09-T07 | Persistence/fault tests | T01–T06 | Missing/truncated index, mismatch, corrupt primary storage, interruption during save/build | Correct exact fallback or fatal storage error |
| P09-T08 | Persistence measurements | T06 | Measure build, serialization, reopen and disk size separately | Recorded results |

**Gate P09:** FR7 satisfied; persisted index loads without training, all committed search data recoverable, old index references invalidated. Start P12 and prepare P13 immediately.

## 13. P10 — Optional additional ANN algorithms (S)

Only if P09 and the mandatory demo/benchmark schedule are secure. Each algorithm requires its own approved detailed design before implementation.

| ID | Module | Dependencies | Approach | Evidence |
|---|---|---|---|---|
| P10-T01 | LSH projections/hash | P09,P06 | Seeded random hyperplanes, sign bits, independent tables | Exact signatures on fixtures |
| P10-T02 | LSH bucket index/search | T01 | Map hash to members; union and deduplicate candidates; rerank cosine | Candidate coverage and recall sweeps |
| P10-T03 | LSH persistence | T02 | Custom format and source generation validation | Reload equivalence |
| P10-T04 | HNSW graph foundation | P09,P06 | Independently implement random levels and bounded adjacency | Degree/level invariants |
| P10-T05 | HNSW insertion/search | T04 | Greedy upper layers, bounded layer-0 best-first queues, neighbor selection | Graph validation and recall |
| P10-T06 | HNSW persistence | T05 | Persist graph and config independently | Reload and candidate validity |
| P10-T07 | Comparative analysis | completed LSH/HNSW tasks | Same queries/hardware, parameter sweeps | Recall-speed-memory plots |

Completing one good optional algorithm is preferable to incomplete support for both. Do not promise HNSW performance or memory before measurement.

**Gate P10 (if undertaken):** custom algorithm plus tests, persistence, reproducible comparison and limitations.

## 14. P11 — Optional database and performance features (S)

Choose only independently scoped experiments with documented benefit. Existing baseline invariants remain mandatory.

| ID | Module | Depends | Approach | Evidence |
|---|---|---|---|---|
| P11-T01 | Dynamic index insertion / update | P09 | Append new record version, invalidate/rebuild index; incremental ANN only if separately approved | No stale results |
| P11-T02 | deletion_manager.py | P05,T01 or independent append design | Append tombstone, update active map, invalidate indexes | Deleted IDs never returned |
| P11-T03 | compaction_manager.py | T02 | Rewrite live rows into new generation and atomically publish; remap directory | Space reclaimed, search parity |
| P11-T04 | query/metadata_filter.py | P07,P09 | Initial strict equality predicates, filter prior to ranking, expand ANN/fallback when needed | Eligible results and coverage semantics |
| P11-T05 | Cluster-local vector layout | P09,T03 if rewriting primary store | Test physically contiguous clusters or read-optimized copy | I/O locality vs rebuild cost |
| P11-T06 | Scalar quantization | P06 | Encode INT8 with scale and reconstruction; exact rerank where retained | Compression/error/recall |
| P11-T07 | Product Quantization | P08,T06 or approved independent design | Subspace codebooks using custom K-Means and lookup tables | Memory and recall trade-offs |
| P11-T08 | Parallel processing | P09 | Separate query tasks or disjoint candidate blocks, deterministic merge, thread/BLAS limits | Throughput and p95 |
| P11-T09 | Custom buffer pool | P03 | Compare bounded FIFO/LRU/Clock cache to OS-managed memmap | Cache hit rate, RSS and I/O |
| P11-T10 | Adaptive query planner | P09,benchmark data | Fit measured exact/ANN crossover rule for appropriate workloads | Held-out timings |
| P11-T11 | C++ native acceleration | measured hotspot | Profile, justify native code, retain Python reference, pybind11 if approved | Correctness and actual speedup incl. transfer costs |

Multiple writers, full WAL, distributed operation and arbitrary page-store redesign are outside v1. Optional work must not weaken default exact correctness, committed-manifest semantics or portability.

**Gate P11 (per chosen feature):** test correctness, preserve APIs, measure cost/benefit, record limitations; defer unused tasks.

## 15. P12 — SDK, CLI and document intelligence (M)

**Goal:** practical user-visible proof of core engine and at least one interface.  
**Prerequisites:** P09; P10/P11 not required. **Design references:** sections 11–12.

| ID | Module | Depends | Approach | Evidence |
|---|---|---|---|---|
| P12-T01 M | SDK packaging | P09 | Export VectorForge/database/collection public APIs; document signatures and exceptions | Clean external import and example |
| P12-T02 M | examples/basic_search.py | T01 | Create collection, bulk insert payloads, exact/IVF, save/reopen | Runnable example |
| P12-T03 B | cli/main.py | T01 | argparse create/import/build/search/stats/save/load; safe JSON/NPY with allow_pickle=False | CLI integration on temp data |
| P12-T04 M | applications/.../document_parser.py | T01 | Parse permitted public PDF/DOCX/TXT; preserve source page/paragraph metadata | Parsed fixtures |
| P12-T05 M | chunker.py | T04 | Deterministic token windows, default 256 tokens with 32 overlap subject to embedding limit | No gaps; source boundaries |
| P12-T06 M | embedding_generator.py | T05 | Pretrained model with pinned identity/revision, matching query model | Correct dimension and finite output |
| P12-T07 M | document_ingestion.py | T06 | Stable ID allocation or mapping, actual text payload, provenance metadata, batch insert | End-to-end ingestion |
| P12-T08 M | semantic_search.py | T07 | Query embedding -> VectorForge -> ranked chunks with source and optional stats | Practical search working with exact and IVF |
| P12-T09 B | Demo scenario | T08 | Use public/synthetic documents, relevant queries, compare modes; show retrieved content and provenance | Reproducible recorded instructions |
| P12-T10 S | context_builder.py/document_generator.py | T08 | Optional grounded synthesis and DOCX with source evidence | Generated file distinguishes citations and generated claims |
| P12-T11 S | api/ and web UI | T01,T08 | FastAPI/Pydantic or lightweight UI; use SDK, safe input validation | Request and demo tests |

SDK already satisfies FR8; minimal CLI helps reproduce. FR10 needs one real retrieval application, not LLM generation. Do not send private source documents to third-party services without authorization or commit them to Git.

**Gate P12:** installation/example, actual document chunk retrieval with source, demo instructions and public interface. FR8 and FR10 demonstrated.

## 16. P13 — Benchmarks, experimental analysis and submission (M)

Measurement scripts are built incrementally in earlier phases; finalize and rerun after implementation is stable. **Prerequisites:** P07/P08/P09 for engine evaluation, P12 for final integration. **Design reference:** section 17.

### 16.1 Ordered benchmark tasks

| ID | Module / task | Approach | Acceptance evidence |
|---|---|---|---|
| P13-T01 | benchmarks/dataset_generator.py | Seeded unstructured and clustered synthetic Float32 data; 1K/10K/100K, D=128; optional real and 1M | Config and dataset generation reproducible |
| P13-T02 | query_generator.py | Independent query vectors, matching metric/dimensions, fixed seed | No accidental training/query leakage |
| P13-T03 | ground_truth.py | Optimized exact search, validate small fixtures against independent oracle | Stored exact IDs/scores |
| P13-T04 | benchmark_runner.py | Warm-up, repeated exact/ANN searches, timing separate from embedding/model/I/O setup as defined | Per-query raw results, actual index/fallback |
| P13-T05 | parameter_sweep.py | nlist 16/32/64/128/256 where valid; nprobe 1/2/4/8/16/all; K 1/5/10/50/100; control other parameters | Config table and recorded sweeps |
| P13-T06 | metrics_collector.py | Recall@K, mean/p50/p95/p99, speedup, index build time, logical/index bytes, RSS, candidate counts | Correct formulas and units |
| P13-T07 | build_memory_benchmark.py | Separate training, assignment, list construction, serialization and load; monitor memory peak | Build and memory evidence |
| P13-T08 | results_exporter.py | CSV/JSON, seeds, hardware, software, BLAS threads, cache conditions | Machine-readable data |
| P13-T09 | plot_generator.py | Recall-latency, scaling, memory, build time, speedup | Plots backed by raw rows, units/labels |
| P13-T10 | Experimental report | Explain trade-offs, failures, complexity and optimizations; distinguish theoretical from measured | Conclusions reproducible |
| P13-T11 | Regression / stress | Run full suite, supported OS checks, large-scale search, reload and fault tests | Exact commands/output and known issues |
| P13-T12 | README and docs | Install, execution, CLI examples, benchmark commands, architecture references and caveats | Fresh clone walkthrough |
| P13-T13 | Demo video | <=10 minutes; demonstrate implementation, data flow, searches, benchmark plots and limitations | Public accessible link in README |
| P13-T14 | Submission audit | FR checklist, dependencies check, no private data/secrets, public repo and README links | Student-controlled final submission |

### 16.2 Minimum experimental matrix

| Dataset | N | D | Required |
|---|---:|---:|---|
| Synthetic small | 1,000 | 128 | Yes |
| Synthetic medium | 10,000 | 128 | Yes |
| Synthetic large | 100,000 | 128 | Yes |
| Clustered variants | same scales | 128 | Recommended |
| Real document embeddings | actual available count | model dimension | Practical demo |
| Million-scale | 1,000,000 | 128+ | Stretch |

Start with 100 independent queries, K=10, seed 42; measure exact, IVF with selective probes and exhaustive probes for correctness. Use e.g. 5 warm-up queries and 3 measured repetitions as provisional protocol; record any changes before running the series. Sweep nlist and nprobe one factor at a time first, then select meaningful combinations; do not run an infeasibly large Cartesian grid without time budget. The same data, query order, metric, thread count and timing boundary apply to comparisons. Use exact as ground truth, not third-party ANN. For recall only include queries with at least K exact eligible records or label separate denominator; never mix metrics silently.

### 16.3 Suggested results schema

```text
run_id,dataset,seed,n,d,metric,index_requested,index_actual,
nlist,nprobe,k,query_id,repetition,latency_ns,exact_ids,
returned_ids,recall_at_k,candidate_count,distance_count,
centroid_distance_count,build_ns,serialize_ns,load_ns,
vector_bytes,index_bytes,rss_bytes,cache_condition,fallback_reason
```

Store environment details separately in run_manifest.json. Logical bytes and RSS are different; peak RSS measurement must state sampling method. Report speedup = exact mean latency / ANN mean latency. Latency includes core result assembly when enabled; use the same inclusion flags on both modes. Separate fallback runs from IVF performance claims. No fabricated numbers or chart placeholders presented as experimental results.

**Gate P13:** all mandatory scales and metrics, parameter sweeps, test evidence, source code, README, accessible demo link and public repository.

## 17. Requirements coverage and final gates

| FR | Primary tasks | Required evidence |
|---|---|---|
| FR1 | P01-T06/07, P03-T05, P05-T04 | Dimensions and unique IDs; reload |
| FR2 | P06-T01–T04 | Independent numerical fixtures |
| FR3 | P07-T02–T07 | Exact result parity |
| FR4 | P08-T01–T09 | K-Means and IVF from scratch |
| FR5 | P06-T05, P07-T05 | Configurable K and deterministic ties |
| FR6 | P05-T03/04, P08-T08 | Atomic bulk and index build |
| FR7 | P09-T02–T07 | Persisted trained index reload |
| FR8 | P12-T01/02 | SDK (CLI supplemental) |
| FR9 | P13-T01–T10 | Raw comparisons and plots |
| FR10 | P12-T04–T09 | Practical semantic document search |

### Definition of done (every phase)

- Required dependency gates passed.
- Code and tests follow approved technical behavior; no prohibited libraries.
- Actual commands and outcomes captured in PROGRESS.md, including failing tests/limitations.
- Numeric/storage correctness tested with independent fixtures and edge cases.
- Performance-sensitive choices supported with recorded measurements.
- README/DESIGN updated only for approved changes; no incomplete task marked complete.
- Student explains the architecture and reasoning; review before proceeding.

### Release checklist

- [ ] All FR1–FR10 verified.
- [ ] Core search and K-Means implemented independently.
- [ ] Actual chunk payload and provenance returned from custom persistent stores.
- [ ] Exact and approximate rankings tested with deterministic ties.
- [ ] Reload and recovery tested; stale index fallback explicit.
- [ ] 1K/10K/100K, D>=128 benchmarks complete.
- [ ] Recall, latency, build time, memory, speedup and parameter plots backed by raw data.
- [ ] Clean install and example from README work.
- [ ] Public repository prepared without private files, credentials or prohibited dependencies.
- [ ] Demo video <=10 minutes and publicly accessible, README link present.
- [ ] Student can explain trade-offs, complexity and limitations.

## 18. Risks and scope controls

| Risk | Mitigation |
|---|---|
| Too many advanced modules | Finish P01–P09, P12 and P13 before optional work |
| Storage bugs delay ANN | Simple append-only fixed vector layout and manifest commits; keep pure math tests independent |
| Numerical discrepancies | Float64 reference accumulation, boundary/tie tests, consistent kernels |
| High K-Means cost | Bounded vectorized blocks, profile C/T, seeded optional training sample only with approved design and complete final assignments |
| Memory overuse | Memmap, bounded block reads, avoid N*C*D intermediate, monitor RSS |
| Platform durability differences | Linux/WSL2 reference, explicit Windows testing and limitations |
| ANN slower than brute force | Honest report, tune C/P and measure crossover; no fabricated wins |
| AI originality concerns | Student-owned implementation and explanation; comply with organizer approval |
| Deadline risk | Defer optional features; reserve final week for benchmarks/docs/video |

## 19. First prompt for Codex

Paste the following in the repository context after putting AGENTS.md, DESIGN.md, this plan and PROGRESS.md at the root.

> Read AGENTS.md, DESIGN.md, IMPLEMENTATION_PLAN.md and PROGRESS.md. Inspect current repository contents and identify whether any implementation exists; do not assume previous progress.
>
> Start only with P01-T01 and P01-T02 (project foundation and canonical enumerations). Describe the proposed files, Python/NumPy setup, enum values, tests and acceptance criteria. Point out conflicts with the existing design if any. Do not implement storage, numerical search, ANN, API or application code. Wait for my approval before changing files. Respect competition AI-use rules; if AI-generated submission code is not permitted, provide pseudocode and review guidance instead.
>
> After approval and permitted implementation, run the relevant tests, report exact commands and observed outcomes, and update PROGRESS.md with evidence only. Stop before starting P01-T03.

## 20. Planning assumptions

Task IDs, grouping, initial test fixture structure, provisional benchmark repetitions and target dates are planning refinements proposed here, not measured effort estimates or completed work. The binary formats, algorithms, persistence and SDK behavior remain those specified in DESIGN.md. No actual code, Git commits, tests or benchmark runs have been performed by creating this plan.

