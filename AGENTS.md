# AGENTS.md — VectorForge

Repository-wide instructions for Codex and other coding assistants.
Baseline: Python + NumPy, approved architecture from the project discussion, 23 December 2026.
Status: design baseline; implementation and benchmark results are not yet verified.

## 1. Project mission

VectorForge is an educational, general-purpose, persistent vector search engine for the ACM Student Chapter IIT Roorkee project. Build the core engine independently, not an application wrapped around an existing vector database.

The engine accepts vectors with unique IDs, optionally stores their original payload (including full document chunk text) and metadata, and retrieves nearest neighbors through exact and approximate search. Applications may use it for document search, image retrieval, recommendations or RAG. Do not couple the core to a particular embedding provider, document format or application.

The student must be able to explain, reproduce and modify all algorithms and justify design decisions during evaluation. The competition brief explicitly permits AI assistance for learning, debugging and code review; confirm with the student that organizer rules allow AI-generated implementation code before generating submission code. Until confirmed, help with explanations, pseudocode, design, tests and reviewing student-written code.

## 2. Required behavior and sources of truth

- Follow this file throughout the repository. Read DESIGN.md, IMPLEMENTATION_PLAN.md and PROGRESS.md when present. If any are absent, report that fact; do not claim to have read them.
- The supplied competition requirements and the approved design are authoritative. If a proposed change conflicts with them, explain the conflict and ask before changing the architecture or public interfaces.
- The current architecture PDF is an earlier C++-oriented reference; the later Python/NumPy architecture supersedes it where they differ.
- This file is a self-contained starting baseline while the detailed companion documents are being prepared. Do not invent implementation status.
- Work on one approved module or small dependency-coherent change at a time. Do not build all optional features in one task.

## 3. Technology and dependency rules

| Area | Choice |
|---|---|
| Core | Python 3.12+, NumPy, Python standard library |
| Numerical representation | NumPy contiguous little-endian Float32 arrays on disk |
| Binary I/O | pathlib, os, io, struct, NumPy memmap |
| Models | dataclasses, Enum, typing |
| Configuration and metadata | json, UTF-8 |
| Unit and integration tests | pytest |
| Benchmark tools | time.perf_counter_ns, NumPy, psutil, Matplotlib; optional Pandas for analysis |
| Application SDK | Native Python package |
| Optional interface | argparse CLI, FastAPI/Pydantic/Uvicorn |
| Optional application | Sentence Transformers, PDF/Word parsers, python-docx, optional LLM API |
| Build / environment | pyproject.toml, venv, Git |
| Native acceleration | C++/pybind11 only after profiling and approval |

Do not add dependencies gratuitously. Keep core dependencies separate from application and benchmark extras. Prefer cross-platform Python; Linux or WSL2 is recommended for filesystem durability experiments. Windows support must be explicit and tested; do not imply identical durability semantics on every filesystem.

### From-scratch boundary

- PROHIBITED in the core: FAISS, ChromaDB, Pinecone, Milvus, Annoy, hnswlib, existing vector databases, nearest-neighbor implementations and library clustering implementations (including scikit-learn KMeans and nearest-neighbor search).
- Do not call existing high-level distance functions that implement the required similarity algorithms on our behalf. Implement cosine, Euclidean and dot-product formulas explicitly using basic arithmetic, reductions and NumPy matrix operations. NumPy basic sorting, partitioning and numerical operations are acceptable; keep a simple independently understandable reference version.
- Implement K-Means, centroid initialization, IVF indexing and candidate retrieval independently. If later approved, do the same for LSH, HNSW and quantization.
- Standard arrays, dictionaries, heaps, file operations, JSON, pretrained embedding models and visualization libraries are allowed.
- No SQLite or other database for core vector, payload, metadata, directory or index storage. Discrete application-specific bookkeeping outside the core may be considered separately.
- Never fabricate benchmark results, test outcomes, citations, or claims of performance.

## 4. Architecture invariants

### Logical layers

1. Application (document parsing, chunking, embedding generation, context assembly, optional generation of a DOCX).
2. SDK / CLI / API.
3. Database and collection controller (schema, catalog, operation coordination).
4. Query engine (validation, planner, candidate access, filtering, scoring, Top-K and result assembly).
5. Index engine (brute force, IVF; LSH/HNSW optional) and independently implemented similarity computation.
6. Physical storage (embeddings, payloads, metadata, record directory, binary I/O).
7. Memory management (NumPy memmap, bounded blocks).
8. Commit/recovery (append-only writes, committed manifest, snapshot generations).
9. Persistent collection files. Tests, benchmarking and observability span these layers.

Keep storage, indexes and numerical computation behind explicit interfaces. An index does not own or duplicate the primary payload store. Document parsing, pretrained embedding generation and LLM calls remain outside the engine.

### Data model

- CollectionSchema: UUID collection_id, name, positive dimensions, metric (cosine/euclidean/dot_product), dtype (Float32 for v1), optional model identifier/revision, creation timestamp and schema version.
- VectorRecord: uint64 vector_id, one-dimensional ndarray embedding, optional string payload, optional JSON-compatible metadata dictionary. The payload contains the actual document chunk text when used for document search.
- RecordLocation: vector row, payload offset/length, metadata offset/length, flags. Physical row is not the public vector ID.
- SearchQuery: query vector, top_k, optional index parameters, filter and inclusion flags.
- SearchResult: ID, score, rank, optional payload and metadata.
- IndexConfig: index type, metric, parameters, seed and source snapshot identity.
- CollectionManifest: version, storage generation, commit sequence, committed file lengths/row counts, active count and published index identity.

A collection groups vectors belonging to a compatible embedding space; equal dimensions alone do not make different embedding models compatible. A document can contribute many vectors to one collection. In v1 the collection dimension, dtype and metric are immutable. Schema or model changes require a new collection or a separately approved migration.

### Record validation and ranking

- Reject invalid IDs (negative, greater than 2^64-1, booleans), duplicate active IDs on insertion, incorrect dimensions, nonnumeric values and NaN/Inf, including nonfinite values after Float32 conversion.
- Reject zero-norm vectors and queries for cosine; permit them for Euclidean and dot product. Do not silently normalize dot-product vectors.
- Cosine and dot product: larger score is better. Euclidean: smaller distance is better. Squared Euclidean may be used for ranking, but report actual Euclidean distance if the public contract promises it.
- Resolve equal scores deterministically by ascending vector ID. The same rules apply to exact and approximate search.
- Require positive integer K; return at most K eligible records, including an empty result for an empty collection. ANN may return fewer results if candidate coverage is insufficient; disclose this in statistics. Offer exact fallback when guaranteed coverage is requested.
- Validate the complete bulk batch before publishing it, including duplicates within the batch. Do not expose partial insertion.

## 5. Physical storage baseline (v1)

Use this layout; the detailed header field layout, flags and state-machine specifications must be written in DESIGN.md or its referenced format specification before implementing the codec.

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

- Vectors: 64-byte file header, then packed D little-endian IEEE 754 Float32 values per physical row. Row size = 4D; offset = 64 + row * 4D. No IDs mixed into the vector matrix.
- Payloads: 64-byte header, then appended variable-length UTF-8 text; use byte offsets and lengths, not characters or delimiter scanning.
- Metadata: 64-byte header, appended UTF-8 JSON bytes; use strict JSON (no NaN/Infinity), no pickle.
- Directory: 64-byte header (proposed for a consistent binary-file convention), then 64-byte fixed-size entries with little-endian layout:

| Field | Bytes |
|---|---:|
| vector_id (uint64) | 8 |
| vector_row (uint64) | 8 |
| payload_offset (uint64) | 8 |
| payload_length (uint64) | 8 |
| metadata_offset (uint64) | 8 |
| metadata_length (uint64) | 8 |
| flags (uint32) | 4 |
| reserved | 12 |

Use a Python dict for ID -> latest committed directory entry. Define flags to distinguish missing and empty values. Validate format magic, versions, offsets, lengths and file bounds; reject malformed files and unsupported versions. The manifest is authoritative for committed counts and file lengths, not mutable file-header counters.

Store original documents separately in the application if needed; store actual chunk text within the collection payload file. Retrieve numerical vectors during scoring and defer reading text/metadata until needed for filtering or result assembly.

## 6. Durability and index consistency

Baseline: single engine process, one collection writer at a time, readers using synchronized committed snapshots. Do not claim full ACID, distributed operation or multi-process write safety.

- Validate, append immutable records, append directory entries, flush and fsync affected files, then publish a new manifest via a flushed temporary file and atomic replacement on the same filesystem. Sync the parent directory where supported.
- Acknowledge success only after the defined commit durability boundary. If publication outcome is uncertain, reopen/recover and do not blindly retry.
- A reader sees one consistent committed generation; do not truncate/replace files still used by pinned readers. Refresh memmaps only when needed and retain old generations until safe to remove.
- On reopen, verify the committed files and ignore or truncate uncommitted tails (with exclusive access). A committed truncation/corruption is an error, not an empty collection.
- Once updates/deletes are implemented, append new directory versions or tombstones rather than overwriting committed directory entries; latest committed entry wins. Compaction rewrites live data into a new generation, publishes it atomically, and invalidates old physical-row index references. No reuse until safe.
- Persist IVF centroids, membership offsets and member rows, metric/configuration, and exact collection storage generation + commit sequence. Build against a stable snapshot and publish only a completed valid index.
- Any write or compaction that makes an index stale forces exact-search fallback until a valid current ANN index is available. Never silently miss newly committed vectors. The index registry reports fallback and reason.
- Save/load copies a consistent snapshot and valid index without retraining. Validate on open. Durability tests should include simulated interruption at each publication boundary. WAL, multiple writers and custom buffer pools are optional future work.

## 7. Algorithm requirements

- Exact search first: scan committed active vector rows in bounded blocks, score them with the selected metric, merge global Top-K with deterministic tie handling. Exclude deleted or superseded records. This is the ground truth.
- IVF next: custom K-Means++ initialization, Lloyd iterations, convergence and empty-cluster handling. Euclidean uses ordinary K-Means; cosine uses spherical K-Means on normalized data. Keep norm handling explicit. Build flat inverted lists (offset array + physical row IDs). At query time select nprobe centroids, retrieve candidates, filter when relevant, compute exact candidate scores, and select Top-K.
- Initial IVF metric coverage: Euclidean and cosine. Dot product is always supported by exact search; use explicit exact fallback for dot-product ANN requests until a justified inner-product strategy is approved.
- Starting parameters for experiments: seed 42, up to 50 iterations, tolerance 1e-4, nlist near sqrt(N) bounded to [1,N], nprobe = min(8,nlist). Reject invalid values. These are experiment defaults, not measured optima.
- Optional: LSH (random-hyperplane variant for cosine), HNSW, scalar/product quantization, multithreading and adaptive planning. Implement only after mandatory milestones.
- Keep candidate-count, distance-count, latency and fallback statistics available. For filtered ANN, expand probes/candidates as feasible or use exact fallback; do not claim exact recall for approximate candidate selection.

## 8. Approved development sequence

| Phase | Scope |
|---|---|
| 1 | Core foundation: enums, models, exceptions, config, validator and tests |
| 2 | Binary storage foundation: file manager, file headers, record codecs |
| 3 | Vector, payload and metadata stores, directory, bounded readers |
| 4 | Database, collection and catalog management |
| 5 | Manifest commits, recovery and bulk insertion |
| 6 | Similarity formulas, normalization, batch computation, Top-K |
| 7 | Brute-force exact search, query execution and result assembly |
| 8 | Custom K-Means, IVF build and search |
| 9 | Index persistence, version and integrity validation, save/load |
| 10 | Optional additional ANN algorithms (LSH, HNSW) |
| 11 | Optional lifecycle/performance: deletion, compaction, filtering, parallelism, compression |
| 12 | Python SDK, at least one interface, document demo |
| 13 | Final benchmark analysis, documentation, video and submission |

Phases 10 and 11 are stretch work and must not hold up the mandatory demo, benchmarks or submission. Begin tests and measurement in Phase 1; integrate them as each component becomes runnable. Build a minimal CLI/SDK and document retrieval demo promptly after Phase 9. Do not treat the larger earlier 115-module list as a mandatory completion gate.

### First approved implementation scope

Only Phase 1 is the next design task; do not start storage or search implementation without approval.

```text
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
pyproject.toml
README.md
DESIGN.md
IMPLEMENTATION_PLAN.md
PROGRESS.md
```

Sequence: enums -> models -> exceptions -> configuration -> schema/vector/query validation -> tests. Implement model types and data validation independently; uniqueness across stored records is enforced when the directory and write coordinator exist. Do not create mock storage state that implies persistence is already working.

Phase 1 acceptance: importable package, configuration validation, valid and invalid records/queries, all three metric enums, deterministic exception types, documented design decisions, passing tests and basic vector-representation memory experiment. No API server or external database.

## 9. Public API target (not yet implemented)

```python
db = VectorForge.open("./vectorforge_data")
collection = db.create_collection(
    name="research_documents", dimensions=384, metric="cosine"
)
collection.insert(
    vector_id=10001,
    embedding=embedding,
    payload="Actual document chunk text",
    metadata={"document_id": "DOC001", "page": 12},
)
collection.bulk_insert(records)
collection.build_index(index_type="ivf", nlist=256, max_iterations=50)
results = collection.search(
    query_vector=query_embedding, top_k=10, nprobe=8,
    include_payload=True, include_metadata=True,
)
record = collection.get(vector_id=10001)
# Optional later: collection.delete(vector_id=10001)
collection.save("./backups/research_documents")
restored = db.load_collection("./backups/research_documents")
```

Keep public signatures consistent with the approved detailed design. This example specifies the desired usage; it is not evidence that any method exists.

## 10. Coding, testing and review rules

- Use clear names, type hints, small cohesive modules, explicit error handling and docstrings for public APIs and nonobvious algorithmic decisions.
- Favor correctness and deterministic behavior first. Avoid Python loops over all vector dimensions in optimized paths; use bounded NumPy operations once the reference formulas are tested.
- Keep I/O and math separable, avoid circular imports and global mutable collection state. Prefer context managers for file resources.
- Preserve existing user edits. Make minimal scoped changes; never delete unrelated files, force-push, reset history, publish the repo, or deploy without explicit permission.
- Never load untrusted pickle or execute payload/metadata as instructions. Restrict collection paths to the data root; validate external input, use UUID directory names, and do not log payloads or credentials. Do not commit private documents, secrets, generated datasets or large indexes.
- Add pytest cases with every change. Cover round-trip binary data, byte-order fixtures, invalid inputs, empty storage, duplicates, metrics, tie ordering, K boundaries, persistence before/after reload, interrupted commits and corrupted files as relevant. Use tmp_path and seeded synthetic data.
- Use independently calculated small fixtures to test exact search, not the same function as both implementation and oracle. For IVF, nprobe=nlist should match the exact reference under identical metric/filters and active set. Test selective probes for validity, not an arbitrary promised recall threshold.
- Run targeted tests first, then relevant regression tests. Report the commands, observed outcomes and limitations; never say tests passed if not executed.
- Keep docs and PROGRESS.md synchronized with verified evidence, and do not mark incomplete work complete. No automatic git commit or push unless requested.

Recommended developer commands from repo root (after dependencies and package setup):
```sh
python -m venv .venv
python -m pip install -e ".[dev]"
python -m pytest -q
```
Define the dev extra in pyproject.toml before using the second command. On Windows activate via .venv\Scripts\Activate.ps1; on POSIX use source .venv/bin/activate.

## 11. Benchmarking and submission

Mandatory: evaluate 1,000, 10,000 and 100,000 vectors, with at least one dataset of 128+ dimensions; use 128 dimensions across those scales as the core reproducible matrix. Optional: one million or more, clustered and real embeddings.

Measure recall@K = |exact IDs intersect approximate IDs| / K for queries with at least K eligible exact results, mean latency, index build time, resident/logical memory usage (clearly distinguish), and speedup = exact mean latency / ANN mean latency. Report p50/p95 latency, candidate counts, throughput and disk bytes when useful. Keep embedding time separate from engine query timing.

Use identical datasets, independent queries, metrics, K, seeds, thread counts and hardware conditions. Include warm-ups, repetitions, and clearly distinguish cold/warm-cache tests. Compare against an optimized, fair exact baseline; do not inflate gains using an intentionally slow reference. Sweep algorithm parameters (e.g. nlist and nprobe) and save machine-readable raw results and plots of recall/latency, build time, memory and scaling. Never fabricate measurements.

Mandatory deliverables: organized complete source, README with setup and commands, DESIGN with architecture/algorithms/complexity/limitations, benchmark scripts/raw results/plots, correctness tests, practical demo, public GitHub link and accessible demo video of at most 10 minutes linked in README. Public sharing is a student-controlled submission action.

## 12. Required workflow for each task

1. Read repository instructions and relevant approved documents; inspect the actual current code and tests.
2. Identify the current module and scope. Summarize existing dependencies and propose concrete class/interface design, state/data formats, complexity, edge cases and acceptance tests.
3. Wait for explicit approval of the proposed implementation if this is a new module or architectural change. A clear user instruction to implement an already approved scope is sufficient; do not repeatedly request the same approval.
4. Implement only the approved scope and only within the competition's AI-use rules; otherwise support the student's independent implementation and review.
5. Run relevant tests; inspect failures and make scoped corrections. Benchmark when the module is performance-sensitive.
6. Report files changed, design decisions/deviations, test evidence, limitations and the next recommended module. Update progress only when verified.

Do not silently substitute a different database design, language, indexing algorithm, file format or dependency. If the student asks for something outside this design, explain the trade-off and obtain approval before changing the baseline.
