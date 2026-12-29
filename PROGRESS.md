# VectorForge — Development Progress Tracker

**Initialized:** 23 December 2026  
**Last updated:** 29 December 2026 (SES-035)
**Plan baseline:** IMPLEMENTATION_PLAN.md v1.0  
**Design baseline:** DESIGN.md v1.0  
**Development rules:** AGENTS.md  
**Repository inspection:** SES-035 started on clean main at 7e49214.

> [Phase 1](docs/phase_1_completion.md), [Phase 2](docs/phase_2_completion.md), [Phase 3](docs/phase_3_completion.md) and [Phase 4](docs/phase_4_completion.md) are technically complete. Student assessment remains separate.

## 1. Current development snapshot

| Indicator | Current recorded value |
|---|---|
| Architecture documents prepared | 4/4 (including this tracker) |
| Total implementation tasks | 114 |
| Core/baseline tasks | 94 |
| Stretch tasks | 20 |
| Verified completed tasks | 32/114 (28.07%) |
| Verified core/baseline tasks completed | 32/94 (34.04%) |
| Verified completed phases | 4/13 (30.77%, P01–P04 technical gates passed) |
| Implementation tests executed | 2,103 passed, 0 failed, 0 skipped with warnings treated as errors (EV-087) |
| Benchmarks executed | VAL-001, VAL-002, REP-001, IO-001 and STO-001. Search benchmarks pending. |
| Latest Git commit | 7e49214 (P05-T01). P05-T02 is local. |
| Current phase | P05 — Durable Writes, Bulk Insertion and Recovery |
| Next proposed tasks | P05-T03 — Bulk Writer, pending approval |
| Implementation approval | Through P05-T02 only |
| Academic AI-use permission | Student confirmed option 1 for generated implementation code |
| Submission target | 20 January 2027 (competition schedule) |

Core completion percentage = DONE non-stretch tasks / 94 * 100. Total completion = DONE tasks / 114 * 100. A deferred stretch task is not counted as DONE. Only count phases whose defined applicable gate has passed; optional phases may instead be marked DEFERRED.

## 2. How Codex must maintain this file

Keep task IDs aligned with the approved plan. Read all four master documents, inspect the source tree, current branch, actual tests and relevant history before changing status. Preserve user edits. Update individual task rows and their associated evidence in the same session; recompute summary counts and phase status from rows. Never mark a task DONE on the basis of generated code alone.

| Status | Meaning |
|---|---|
| NOT_STARTED | No verified work recorded |
| DESIGN_REVIEW | Task design prepared and under review |
| APPROVED | Student has approved scope and permitted assistance |
| IN_PROGRESS | Implementation underway |
| BLOCKED | Waiting for a dependency, decision or correction |
| TESTED | Tests/evidence recorded but review or gate still pending |
| DONE | Approved scope implemented, evidence checked and accepted |
| DEFERRED | Stretch task postponed or removed from current release; reason required |

Use stable evidence IDs (EV-001, EV-002...), decision IDs (DEC-001...), issue IDs (ISS-001...) and session IDs (SES-001...). Record exact commands, observed outcomes, relevant relative paths and commit hash if one actually exists. Do not fabricate dates, durations, tests, recall, performance numbers or Git activity. If a regression invalidates an earlier completion, reopen the task, explain why, and update summary counts.

Priority: M = explicitly mandatory task; B = baseline enhancement; Core = task inherited from a non-optional phase in the implementation plan; S = stretch. M/B/Core count toward the core/baseline tracker. P10/P11 and P12-T10/T11 are optional and must not block the critical path.

## 3. Master document preparation

| File | Status | Evidence |
|---|---|---|
| AGENTS.md | Prepared | Repository instructions based on finalized Python/NumPy architecture |
| DESIGN.md | Prepared | Technical specification v1.0 |
| IMPLEMENTATION_PLAN.md | Prepared | 114 ordered tasks across 13 phases |
| PROGRESS.md | Prepared | This initialized task tracker |

All four documents verified at the repository root in SES-002.

## 4. Phase progress summary

| Phase | Scope | Tasks | Core / stretch | DONE | Status |
|---|---|---:|---:|---:|---|
| P01 | Core Foundation | 11 | 11 / 0 | 11 | DONE (100% technically complete) |
| P02 | Binary Storage Foundation | 5 | 5 / 0 | 5 | DONE (100% technically complete) |
| P03 | Physical Storage Engine | 9 | 9 / 0 | 9 | DONE (100% technically complete) |
| P04 | Database and Collection Management | 5 | 5 / 0 | 5 | DONE (100% technically complete) |
| P05 | Durable Writes, Bulk Insertion and Recovery | 8 | 8 / 0 | 2 | IN_PROGRESS (25%) |
| P06 | Similarity Computation and Top-K | 7 | 7 / 0 | 0 | NOT_STARTED |
| P07 | Exact Search and Query Engine | 8 | 8 / 0 | 0 | NOT_STARTED |
| P08 | IVF and Custom K-Means | 10 | 10 / 0 | 0 | NOT_STARTED |
| P09 | Persistent Index, Save/Load and Integrity | 8 | 8 / 0 | 0 | NOT_STARTED |
| P10 | Additional ANN Algorithms (optional) | 7 | 0 / 7 | 0 | NOT_STARTED |
| P11 | Database and Performance Features (optional) | 11 | 0 / 11 | 0 | NOT_STARTED |
| P12 | SDK, CLI and Document Intelligence | 11 | 9 / 2 | 0 | NOT_STARTED |
| P13 | Benchmarks, Experimental Analysis and Submission | 14 | 14 / 0 | 0 | NOT_STARTED |

Critical path: P01 -> P02 -> P03 -> P04 -> P05 -> P06 -> P07 -> P08 -> P09 -> P12 -> P13. P10 and P11 are stretch work, not prerequisites for the demo or submission. Run tests and preliminary experiments continuously.

## 5. Detailed task tracker

See IMPLEMENTATION_PLAN.md for dependencies and acceptance requirements.

### P01 — Core Foundation

**Technical gate passed.** Package imports, validation, regression tests, representation experiment and documentation verified. The student requested separate future assessment without delaying technical closure.

| Task ID | Module / activity | Priority | Status | Evidence / next action |
|---|---|---|---|---|
| P01-T01 | Project setup / pyproject.toml | M | DONE | EV-001 to EV-005, accepted in SES-003, commit 2d9884d |
| P01-T02 | core/enums.py | M | DONE | EV-003 to EV-005, accepted in SES-003, commit 2d9884d |
| P01-T03 | core/models.py | M | DONE | EV-006 to EV-009, DEC-010 and DEC-011. Student confirmed acceptance and commit bad3259. |
| P01-T04 | core/exceptions.py | M | DONE | EV-010 to EV-012, DEC-012. Student confirmed completion and commit b6b2231. |
| P01-T05 | core/config.py | B | DONE | EV-013 to EV-015, DEC-013. Student confirmed completion and commit d60b979. |
| P01-T06 | core/validator.py schema | M | DONE | EV-016 to EV-018, DEC-014. Student confirmed completion and commit 234bef9. |
| P01-T07 | core/validator.py vector/record | M | DONE | EV-019 to EV-022, DEC-015. Student confirmed completion and commit 8889519. |
| P01-T08 | core/validator.py query/batch | M | DONE | EV-023 to EV-026, DEC-016. Student confirmed completion and commit fae06c9. |
| P01-T09 | tests/test_core.py | M | DONE | EV-027 to EV-030. Student confirmed completion and commit 43c9485. |
| P01-T10 | benchmarks/vector_representation.py | B | DONE | REP-001, EV-031 to EV-034. Completion confirmed at 835f8e3. |
| P01-T11 | Documentation and completion review | B | DONE | EV-034 to EV-036, SES-011. Technical gate passed. |

### P02 — Binary Storage Foundation

**Technical gate passed.** Exact 64-byte layouts, independent golden fixtures, round trips, malformed input rejection and I/O error propagation verified. IO-001 and EV-037–050 support the [completion report](docs/phase_2_completion.md).

| Task ID | Module / activity | Priority | Status | Evidence / next action |
|---|---|---|---|---|
| P02-T01 | Binary File Manager (storage/binary_file.py) | Core | DONE | EV-037 to EV-039, DEC-017. Completion confirmed at 90c706a. |
| P02-T02 | storage/file_header.py | Core | DONE | EV-040 and EV-041, DEC-018. Completion confirmed at a3bbd9d. |
| P02-T03 | storage/record_codec.py | Core | DONE | EV-042 and EV-043, DEC-019. Completion confirmed at 5718cb5. |
| P02-T04 | Binary corruption tests | Core | DONE | EV-044 and EV-045. Completion confirmed at 6d39a00. |
| P02-T05 | I/O microbenchmark | Core | DONE | IO-001, EV-046–049. Completion confirmed at e6f52b6. |

### P03 — Physical Storage Engine

**Phase gate:** Four-file association, row/block access, bounds checks. **Gate status:** Not verified.

| Task ID | Module / activity | Priority | Status | Evidence / next action |
|---|---|---|---|---|
| P03-T01 | Base Storage Interface (storage/base_store.py) | Core | DONE | EV-051, EV-052, DEC-020. Completion confirmed at edcb613. |
| P03-T02 | storage/vector_store.py | Core | DONE | EV-053, EV-054, DEC-021. Completion confirmed at 78c4ec0. |
| P03-T03 | storage/payload_store.py | Core | DONE | EV-055, EV-056, DEC-022. Completion confirmed at 712296f. |
| P03-T04 | storage/metadata_store.py | Core | DONE | EV-057, EV-058, DEC-023. Completion confirmed at e0a65c5. |
| P03-T05 | storage/record_directory.py | Core | DONE | EV-059, EV-060, DEC-024. Completion confirmed at 5650b05. |
| P03-T06 | memory/memory_mapper.py | Core | DONE | EV-061, EV-062, DEC-025. Completion confirmed at 51c41e9. |
| P03-T07 | memory/block_reader.py | Core | DONE | EV-063, EV-064, DEC-026. Completion confirmed at 42ad83c. |
| P03-T08 | Storage integration fixtures | Core | DONE | EV-065, EV-066, DEC-027. Completion confirmed at c9ba157. |
| P03-T09 | Storage benchmark | Core | DONE | STO-001, EV-067–070, DEC-028. Verified at f633039. |

### P04 — Database and Collection Management

**Phase gate:** Separate collections, immutable schema, catalog and ownership tests. **Gate status:** Not verified.

| Task ID | Module / activity | Priority | Status | Evidence / next action |
|---|---|---|---|---|
| P04-T01 | catalog/catalog_manager.py | Core | DONE | EV-071, EV-072, DEC-029. Completion confirmed at 9ee9e89. |
| P04-T02 | catalog/manifest_manager.py (initial) | Core | DONE | EV-073–075, DEC-030. Completion confirmed at ce99bb7. |
| P04-T03 | database.py | Core | DONE | EV-075–077, DEC-031. Completion confirmed at 62b383a. |
| P04-T04 | collection.py | Core | DONE | EV-078–079, DEC-032. Completion confirmed at 281f81c. |
| P04-T05 | Catalog/collection integration | Core | DONE | EV-080–083, DEC-033. Verified at 840cb94. |

### P05 — Durable Writes, Bulk Insertion and Recovery

**Phase gate:** Atomic bulk visibility, recovery and restart tests. **Gate status:** Not verified.

| Task ID | Module / activity | Priority | Status | Evidence / next action |
|---|---|---|---|---|
| P05-T01 | Manifest validation/publication | Core | DONE | EV-084–085, DEC-034. |
| P05-T02 | consistency/commit_manager.py | Core | DONE | EV-086–087, DEC-035. |
| P05-T03 | storage/bulk_writer.py | Core | NOT_STARTED | — |
| P05-T04 | collection.py insert/bulk_insert/get | Core | NOT_STARTED | — |
| P05-T05 | consistency/recovery_manager.py | Core | NOT_STARTED | — |
| P05-T06 | Fault injection | Core | NOT_STARTED | — |
| P05-T07 | Memory mapping lifecycle | Core | NOT_STARTED | — |
| P05-T08 | Bulk/storage benchmark | Core | NOT_STARTED | — |

### P06 — Similarity Computation and Top-K

**Phase gate:** Independent metric fixtures, deterministic Top-K, microbenchmark. **Gate status:** Not verified.

| Task ID | Module / activity | Priority | Status | Evidence / next action |
|---|---|---|---|---|
| P06-T01 | computation/dot_product.py | Core | NOT_STARTED | — |
| P06-T02 | computation/euclidean.py | Core | NOT_STARTED | — |
| P06-T03 | computation/normalization.py | Core | NOT_STARTED | — |
| P06-T04 | computation/cosine.py | Core | NOT_STARTED | — |
| P06-T05 | computation/topk.py | Core | NOT_STARTED | — |
| P06-T06 | Kernel tests | Core | NOT_STARTED | — |
| P06-T07 | Microbenchmark | Core | NOT_STARTED | — |

### P07 — Exact Search and Query Engine

**Phase gate:** End-to-end exact search and reliable ground truth. **Gate status:** Not verified.

| Task ID | Module / activity | Priority | Status | Evidence / next action |
|---|---|---|---|---|
| P07-T01 | indexes/base_index.py | Core | NOT_STARTED | — |
| P07-T02 | indexes/brute_force.py | Core | NOT_STARTED | — |
| P07-T03 | query/candidate_manager.py | Core | NOT_STARTED | — |
| P07-T04 | query/query_planner.py | Core | NOT_STARTED | — |
| P07-T05 | query/query_executor.py | Core | NOT_STARTED | — |
| P07-T06 | query/result_builder.py | Core | NOT_STARTED | — |
| P07-T07 | collection.py search/search_with_stats | Core | NOT_STARTED | — |
| P07-T08 | Exact benchmark / ground truth | Core | NOT_STARTED | — |

### P08 — IVF and Custom K-Means

**Phase gate:** Custom IVF, exhaustive-probe parity, initial measured comparison. **Gate status:** Not verified.

| Task ID | Module / activity | Priority | Status | Evidence / next action |
|---|---|---|---|---|
| P08-T01 | indexes/ivf/kmeans.py initialization | Core | NOT_STARTED | — |
| P08-T02 | kmeans.py Lloyd training | Core | NOT_STARTED | — |
| P08-T03 | centroids.py spherical K-Means | Core | NOT_STARTED | — |
| P08-T04 | Final centroid assignment | Core | NOT_STARTED | — |
| P08-T05 | inverted_lists.py | Core | NOT_STARTED | — |
| P08-T06 | ivf_index.py candidate discovery | Core | NOT_STARTED | — |
| P08-T07 | Planner integration | Core | NOT_STARTED | — |
| P08-T08 | collection.py build_index | Core | NOT_STARTED | — |
| P08-T09 | IVF correctness suite | Core | NOT_STARTED | — |
| P08-T10 | Initial ANN experiments | Core | NOT_STARTED | — |

### P09 — Persistent Index, Save/Load and Integrity

**Phase gate:** Index reload without training, save/load and fallback tests. **Gate status:** Not verified.

| Task ID | Module / activity | Priority | Status | Evidence / next action |
|---|---|---|---|---|
| P09-T01 | indexes/index_registry.py | Core | NOT_STARTED | — |
| P09-T02 | indexes/index_serializer.py save | Core | NOT_STARTED | — |
| P09-T03 | index_serializer.py load | Core | NOT_STARTED | — |
| P09-T04 | Manifest index publication | Core | NOT_STARTED | — |
| P09-T05 | collection save | Core | NOT_STARTED | — |
| P09-T06 | database load_collection | Core | NOT_STARTED | — |
| P09-T07 | Persistence/fault tests | Core | NOT_STARTED | — |
| P09-T08 | Persistence measurements | Core | NOT_STARTED | — |

### P10 — Additional ANN Algorithms (optional)

**Phase gate:** If undertaken: custom ANN, tests, persistence and measured comparison. **Gate status:** Not verified.

| Task ID | Module / activity | Priority | Status | Evidence / next action |
|---|---|---|---|---|
| P10-T01 | LSH projections/hash | S | NOT_STARTED | — |
| P10-T02 | LSH bucket index/search | S | NOT_STARTED | — |
| P10-T03 | LSH persistence | S | NOT_STARTED | — |
| P10-T04 | HNSW graph foundation | S | NOT_STARTED | — |
| P10-T05 | HNSW insertion/search | S | NOT_STARTED | — |
| P10-T06 | HNSW persistence | S | NOT_STARTED | — |
| P10-T07 | Comparative analysis | S | NOT_STARTED | — |

### P11 — Database and Performance Features (optional)

**Phase gate:** If undertaken: correctness, compatibility and measured benefit. **Gate status:** Not verified.

| Task ID | Module / activity | Priority | Status | Evidence / next action |
|---|---|---|---|---|
| P11-T01 | Dynamic index insertion / update | S | NOT_STARTED | — |
| P11-T02 | deletion_manager.py | S | NOT_STARTED | — |
| P11-T03 | compaction_manager.py | S | NOT_STARTED | — |
| P11-T04 | query/metadata_filter.py | S | NOT_STARTED | — |
| P11-T05 | Cluster-local vector layout | S | NOT_STARTED | — |
| P11-T06 | Scalar quantization | S | NOT_STARTED | — |
| P11-T07 | Product Quantization | S | NOT_STARTED | — |
| P11-T08 | Parallel processing | S | NOT_STARTED | — |
| P11-T09 | Custom buffer pool | S | NOT_STARTED | — |
| P11-T10 | Adaptive query planner | S | NOT_STARTED | — |
| P11-T11 | C++ native acceleration | S | NOT_STARTED | — |

### P12 — SDK, CLI and Document Intelligence

**Phase gate:** Runnable SDK and practical retrieval of actual chunks with provenance. **Gate status:** Not verified.

| Task ID | Module / activity | Priority | Status | Evidence / next action |
|---|---|---|---|---|
| P12-T01 | SDK packaging | M | NOT_STARTED | — |
| P12-T02 | examples/basic_search.py | M | NOT_STARTED | — |
| P12-T03 | cli/main.py | B | NOT_STARTED | — |
| P12-T04 | applications/.../document_parser.py | M | NOT_STARTED | — |
| P12-T05 | chunker.py | M | NOT_STARTED | — |
| P12-T06 | embedding_generator.py | M | NOT_STARTED | — |
| P12-T07 | document_ingestion.py | M | NOT_STARTED | — |
| P12-T08 | semantic_search.py | M | NOT_STARTED | — |
| P12-T09 | Demo scenario | B | NOT_STARTED | — |
| P12-T10 | context_builder.py/document_generator.py | S | NOT_STARTED | — |
| P12-T11 | api/ and web UI | S | NOT_STARTED | — |

### P13 — Benchmarks, Experimental Analysis and Submission

**Phase gate:** All FRs, benchmarks, tests, documentation, demo and submission audit. **Gate status:** Not verified.

| Task ID | Module / activity | Priority | Status | Evidence / next action |
|---|---|---|---|---|
| P13-T01 | benchmarks/dataset_generator.py | Core | NOT_STARTED | — |
| P13-T02 | query_generator.py | Core | NOT_STARTED | — |
| P13-T03 | ground_truth.py | Core | NOT_STARTED | — |
| P13-T04 | benchmark_runner.py | Core | NOT_STARTED | — |
| P13-T05 | parameter_sweep.py | Core | NOT_STARTED | — |
| P13-T06 | metrics_collector.py | Core | NOT_STARTED | — |
| P13-T07 | build_memory_benchmark.py | Core | NOT_STARTED | — |
| P13-T08 | results_exporter.py | Core | NOT_STARTED | — |
| P13-T09 | plot_generator.py | Core | NOT_STARTED | — |
| P13-T10 | Experimental report | Core | NOT_STARTED | — |
| P13-T11 | Regression / stress | Core | NOT_STARTED | — |
| P13-T12 | README and docs | Core | NOT_STARTED | — |
| P13-T13 | Demo video | Core | NOT_STARTED | — |
| P13-T14 | Submission audit | Core | NOT_STARTED | — |

## 6. Phase 1 immediate execution checklist

Do not start storage implementation before the Phase 1 gate. The student's first coding session must be limited to repository setup and enumerations unless separately approved.

- [x] Place the four master Markdown documents at the VectorForge repository root.
- [x] Inspect existing files, branch and Git status; note whether project is empty.
- [x] Confirm Python version, virtual environment and permitted AI-use scope.
- [x] Review P01-T01 and P01-T02 with the student; obtain approval before modifications.
- [x] Set up package metadata and canonical enums; run focused import/enum tests.
- [x] Record actual evidence and review before starting P01-T03.
- [x] Implement and test the nine P01-T03 data models.
- [x] Obtain student acceptance of P01-T03 before advancing.
- [x] Implement and test the P01-T04 exception hierarchy.
- [x] Obtain student acceptance of P01-T04.
- [x] Implement and test P01-T05 engine configuration.
- [x] Obtain student acceptance of P01-T05.
- [x] Implement and test P01-T06 collection schema validation.
- [x] Obtain student acceptance of P01-T06.
- [x] Implement and test P01-T07 individual records and metadata.
- [x] Obtain student acceptance of P01-T07.
- [x] Implement query and batch validation.
- [x] Obtain student acceptance of P01-T08.
- [x] Execute Phase 1 tests.
- [x] Obtain student acceptance of P01-T09.
- [x] Execute NumPy representation experiment.
- [x] Confirm completion of P01-T10.
- [x] Verify technical gate and prepare future assessment checklist. Student understanding remains unassessed.

### Start-of-session environment record

| Field | Observed value |
|---|---|
| Repository path | `C:\Users\ARPIT AGARWAL\VectorForge` |
| Branch | main, clean at start |
| HEAD commit | 512c17ee02afbe3f08c4bf49c20c5ffc8e4d2892 |
| OS / Python version | Windows build 26300, CPython 3.13.7 AMD64 |
| NumPy / pytest versions | 2.5.5 / 9.2.0 |
| Virtual environment | Existing .venv and clean .venv-p01 for verification |
| Existing test baseline | No tests at start |
| Student approval / AI-use scope | T01 and T02 approved, option 1 confirmed |

### Historical first-session prompt

> Read AGENTS.md, DESIGN.md, IMPLEMENTATION_PLAN.md and PROGRESS.md. Inspect the actual repository, Git status and development environment. Reconcile existing progress with this tracker using evidence. Start only with P01-T01 and P01-T02: project setup and canonical enumerations. Describe files, dependencies, design, tests and acceptance criteria, and wait for approval before modifying files. Respect competition AI-use rules, and do not start storage, search, ANN or application modules. When the approved work is done, record commands, test outcomes, limitations and the next task in PROGRESS.md.

## 7. Functional requirements traceability

| Requirement | Plan tasks | Status | Evidence |
|---|---|---|---|
| FR1 Unique IDs and configurable dimensions | P01-T06/T07, P03-T05, P05-T04 | Not verified | — |
| FR2 Three similarity metrics | P06-T01–T04 | Not verified | — |
| FR3 Exact nearest-neighbor search | P07-T02–T07 | Not verified | — |
| FR4 ANN from scratch | P08-T01–T09 | Not verified | — |
| FR5 Configurable Top-K | P06-T05, P07-T05 | Not verified | — |
| FR6 Bulk insertion and index construction | P05-T03/T04, P08-T08 | Not verified | — |
| FR7 Disk save/load | P09-T02–T07 | Not verified | — |
| FR8 Public interface | P12-T01/T02 | Not verified | — |
| FR9 Benchmark against brute force | P13-T01–T10 | Not verified | — |
| FR10 Practical demo | P12-T04–T09 | Not verified | — |

## 8. Test and validation evidence log

Checks used Windows and Python 3.13.7 from the repository root unless indicated. Each row identifies the base revision for local changes.

| Evidence ID | Date | Task(s) | Test command / fixture | Actual result (passed/failed/skipped) | Artifact or log path | Commit/revision |
|---|---|---|---|---|---|---|
| EV-001 | 2026-12-23 | P01-T01 | `.\.venv\Scripts\python.exe -m pip install -e ".[dev]"` | Sandbox blocked setuptools (WinError 10013). Retry with network access installed 0.1.0. | pyproject.toml | 512c17e + local |
| EV-002 | 2026-12-23 | P01-T01 | `.\.venv\Scripts\python.exe -m venv .venv-p01` then `.\.venv-p01\Scripts\python.exe -m pip install -e ".[dev]"` | Clean editable installation succeeded | pyproject.toml | 512c17e + local |
| EV-003 | 2026-12-23 | P01-T01/T02 | `.\.venv\Scripts\python.exe -m pytest -q tests/test_core.py` | 17 passed in 0.15s | tests/test_core.py | 512c17e + local |
| EV-004 | 2026-12-23 | P01-T01/T02 | `.\.venv\Scripts\python.exe -m pytest -q` | Full suite, 17 passed in 0.07s | tests/test_core.py | 512c17e + local |
| EV-005 | 2026-12-23 | P01-T01/T02 | `.\.venv-p01\Scripts\python.exe -m pytest -q` | Clean environment, 17 passed in 0.12s. Isolated import below succeeded. | tests/test_core.py | 512c17e + local |
| EV-006 | 2026-12-23 | P01-T03 | `.\.venv\Scripts\python.exe -B -I -m pytest -q -p no:cacheprovider tests/test_core.py -k "not package_import and not canonical_members and not unknown_value and not strict_enum_input"` | 32 passed, 17 deselected in 0.78s | tests/test_core.py | 2d9884d + local |
| EV-007 | 2026-12-23 | P01-T01/T02 | `.\.venv\Scripts\python.exe -B -I -m pytest -q -p no:cacheprovider tests/test_core.py -k "package_import or canonical_members or unknown_value or strict_enum_input"` | 17 passed, 32 deselected in 0.46s | tests/test_core.py | 2d9884d + local |
| EV-008 | 2026-12-23 | P01-T01–T03 | `.\.venv\Scripts\python.exe -B -I -m pytest -q -p no:cacheprovider` | Full suite, 49 passed in 0.93s | tests/test_core.py | 2d9884d + local |
| EV-009 | 2026-12-23 | P01-T01–T03 | `.\.venv-p01\Scripts\python.exe -B -I -m pytest -q -p no:cacheprovider` | Second environment, 49 passed in 0.78s | tests/test_core.py | 2d9884d + local |
| EV-010 | 2026-12-23 | P01-T04 | `.\.venv\Scripts\python.exe -B -I -m pytest -q -p no:cacheprovider tests/test_core.py -k test_exception` | 22 passed, 49 deselected in 1.08s | tests/test_core.py | bad3259 + local |
| EV-011 | 2026-12-23 | P01-T01–T03 | `.\.venv\Scripts\python.exe -B -I -m pytest -q -p no:cacheprovider tests/test_core.py -k "not test_exception"` | 49 passed, 22 deselected in 1.70s | tests/test_core.py | bad3259 + local |
| EV-012 | 2026-12-23 | P01-T01–T04 | `.\.venv\Scripts\python.exe -B -I -m pytest -q -p no:cacheprovider` | Full suite, 71 passed in 1.66s | tests/test_core.py | bad3259 + local |
| EV-013 | 2026-12-23 | P01-T05 | `.\.venv\Scripts\python.exe -B -I -m pytest -q -p no:cacheprovider tests/test_core.py -k test_config` | 95 passed, 71 deselected in 2.64s | tests/test_core.py | b6b2231 + local |
| EV-014 | 2026-12-23 | P01-T01–T04 | `.\.venv\Scripts\python.exe -B -I -m pytest -q -p no:cacheprovider tests/test_core.py -k "not test_config"` | 71 passed, 95 deselected in 1.67s | tests/test_core.py | b6b2231 + local |
| EV-015 | 2026-12-23 | P01-T01–T05 | `.\.venv\Scripts\python.exe -B -I -m pytest -q -p no:cacheprovider` | Full suite, 166 passed in 2.87s | tests/test_core.py | b6b2231 + local |
| EV-016 | 2026-12-24 | P01-T06 | `.\.venv\Scripts\python.exe -B -I -m pytest -q -p no:cacheprovider tests/test_core.py -k test_validate_schema` | 152 passed, 166 deselected in 2.55s | tests/test_core.py | d60b979 + local |
| EV-017 | 2026-12-24 | P01-T01–T05 | `.\.venv\Scripts\python.exe -B -I -m pytest -q -p no:cacheprovider tests/test_core.py -k "not test_validate_schema"` | 166 passed, 152 deselected in 1.45s | tests/test_core.py | d60b979 + local |
| EV-018 | 2026-12-24 | P01-T01–T06 | `.\.venv\Scripts\python.exe -B -I -m pytest -q -p no:cacheprovider` | Full suite, 318 passed in 1.60s | tests/test_core.py | d60b979 + local |
| EV-019 | 2026-12-24 | P01-T07 | `.\.venv\Scripts\python.exe -B -I -m pytest -q -p no:cacheprovider tests/test_core.py -k test_record_ --tb=short` | 191 passed, 318 deselected in 2.89s. Corrected one unitless timedelta fixture warning. | tests/test_core.py | 234bef9 + local |
| EV-020 | 2026-12-24 | P01-T07 | `.\.venv\Scripts\python.exe -B -I -m pytest -q -p no:cacheprovider tests/test_core.py -k test_record_ -W error` | 191 passed, 318 deselected in 3.30s | tests/test_core.py | 234bef9 + local |
| EV-021 | 2026-12-24 | P01-T01–T06 | `.\.venv\Scripts\python.exe -B -I -m pytest -q -p no:cacheprovider tests/test_core.py -k "not test_record_" -W error` | 318 passed, 191 deselected in 4.08s | tests/test_core.py | 234bef9 + local |
| EV-022 | 2026-12-24 | P01-T01–T07 | `.\.venv\Scripts\python.exe -B -I -m pytest -q -p no:cacheprovider -W error` | Full suite, 509 passed in 5.13s | tests/test_core.py | 234bef9 + local |
| EV-023 | 2026-12-24 | P01-T08 | `.\.venv\Scripts\python.exe -B -I -m pytest -q -p no:cacheprovider -W error tests/test_core.py -k test_validate_query_` | 168 passed, 589 deselected in 3.58s | tests/test_core.py | 8889519 + local |
| EV-024 | 2026-12-24 | P01-T08 | `.\.venv\Scripts\python.exe -B -I -m pytest -q -p no:cacheprovider -W error tests/test_core.py -k test_validate_batch_` | 80 passed, 677 deselected in 2.61s | tests/test_core.py | 8889519 + local |
| EV-025 | 2026-12-24 | P01-T01–T07 | `.\.venv\Scripts\python.exe -B -I -m pytest -q -p no:cacheprovider -W error tests/test_core.py -k "not test_validate_query_ and not test_validate_batch_"` | 509 passed, 248 deselected in 5.54s | tests/test_core.py | 8889519 + local |
| EV-026 | 2026-12-24 | P01-T01–T08 | `.\.venv\Scripts\python.exe -B -I -m pytest -q -p no:cacheprovider -W error` | 757 passed in 7.15s | tests/test_core.py | 8889519 + local |
| EV-027 | 2026-12-24 | P01-T09 | `.\.venv\Scripts\python.exe -B -I -m pytest -q -p no:cacheprovider -W error -ra -k "phase1 or package_import or validate_batch_disjoint"` | 40 passed, 749 deselected in 2.80s | tests/test_core.py | fae06c9 + local |
| EV-028 | 2026-12-24 | P01-T09 | `.\.venv\Scripts\python.exe -B -I -m pytest -q -p no:cacheprovider -W error -ra -k "not phase1"` | 761 passed, 28 deselected in 6.92s | tests/test_core.py | fae06c9 + local |
| EV-029 | 2026-12-24 | P01-T09 | `.\.venv\Scripts\python.exe -B -I -m pytest -q -p no:cacheprovider -W error -ra` | 789 passed, 0 failed, 0 skipped in 7.12s | tests/test_core.py | fae06c9 + local |
| EV-030 | 2026-12-24 | P01-T09 | From an empty temporary directory using the absolute .venv interpreter path and `-B -I -c "from vectorforge.core import config,enums,exceptions,models,validator; from pathlib import Path; assert not list(Path.cwd().iterdir())"` | Imports passed and directory remained empty | Editable installation | fae06c9 + local |
| EV-031 | 2026-12-24 | P01-T10 | `.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider -W error -ra tests/test_vector_representation.py` | 24 passed in 18.29s | tests/test_vector_representation.py | 43c9485 + local |
| EV-032 | 2026-12-24 | P01-T10 | `.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider -W error -ra tests/test_core.py` | 789 passed in 7.39s | tests/test_core.py | 43c9485 + local |
| EV-033 | 2026-12-24 | P01-T10 | `.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider -W error -ra` | 813 passed in 26.69s | tests/ | 43c9485 + local |
| EV-034 | 2026-12-24 | P01-T11 | Review run with the EV-035 command. Recalculated REP-001 medians from CSV and compared the benchmark script SHA-256 with its manifest. | 813 passed in 33.27s. Script digest and 126/126 medians matched. | tests/, benchmarks/results/ | 835f8e3 |
| EV-035 | 2026-12-24 | P01-T11 | `.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider -W error -ra` with MPLCONFIGDIR set as in REP-001 | Final regression, 813 passed in 32.92s with no failures or skips | tests/ | 835f8e3 |
| EV-036 | 2026-12-24 | P01-T11 | Executed the README Python block with `.\.venv\Scripts\python.exe -B` and asserted dtype and K | Printed `float32 Each vector represents one paragraph. 3` | README.md | 835f8e3 + local docs |
| EV-037 | 2026-12-25 | P02-T01 | `.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider -W error -ra tests/test_binary_file.py` | 47 passed in 1.36s | tests/test_binary_file.py | f3f33d2 + local |
| EV-038 | 2026-12-25 | P01 regression | `.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider -W error -ra tests/test_core.py tests/test_vector_representation.py` | 813 passed in 28.99s | Phase 1 suites | f3f33d2 + local |
| EV-039 | 2026-12-25 | Full suite | `.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider -W error -ra` | 860 passed in 21.69s | tests/ | f3f33d2 + local |
| EV-040 | 2026-12-25 | P02-T02 | `.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider -W error -ra tests/test_file_header.py` | 150 passed in 1.47s | tests/test_file_header.py | 90c706a + local |
| EV-041 | 2026-12-25 | Full regression | `.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider -W error -ra` | 1,010 passed in 33.97s | tests/ | 90c706a + local |
| EV-042 | 2026-12-25 | P02-T03 | `.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider -W error -ra tests/test_record_codec.py` | 172 passed in 0.61s | tests/test_record_codec.py | a3bbd9d + local |
| EV-043 | 2026-12-25 | Full regression | `.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider -W error -ra` | 1,182 passed in 30.20s | tests/ | a3bbd9d + local |
| EV-044 | 2026-12-25 | P02-T04 | `.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider -W error -ra tests/test_binary_corruption.py` | 117 passed in 7.07s | tests/test_binary_corruption.py | 5718cb5 + local |
| EV-045 | 2026-12-25 | Full regression | `.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider -W error -ra` | 1,299 passed in 38.92s | tests/ | 5718cb5 + local |
| EV-046 | 2026-12-25 | P02-T05 | `.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider -W error -ra tests/test_file_io_benchmark.py` | 18 passed in 18.92s | tests/test_file_io_benchmark.py | 6d39a00 + local |
| EV-047 | 2026-12-25 | Full regression | `.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider -W error -ra` | 1,317 passed in 47.06s | tests/ | 6d39a00 + local |
| EV-048 | 2026-12-25 | P01–P02 | `.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider -W error -ra` with IO-001 Matplotlib cache setting | 1,317 passed in 54.95s, 0 failed, 0 skipped | tests/ | e6f52b6 |
| EV-049 | 2026-12-25 | P02 review | Compared struct.calcsize with both codec sizes. Audited IO-001 script digest, byte and call counts, raw medians and PNG integrity. | Both formats 64 bytes. 468 verified passes, 156/156 medians matched, five PNGs verified. No full benchmark rerun. | benchmarks/results/file_io/, vectorforge/storage/ | e6f52b6 |
| EV-050 | 2026-12-25 | P02 documentation | Ran both README Python examples using `.\.venv\Scripts\python.exe -B` | Expected Float32 output and verified 128-byte directory round trip in temporary storage | README.md | e6f52b6 + local docs |
| EV-051 | 2026-12-26 | P03-T01 | `.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider -W error -ra tests/test_base_store.py --tb=short` | 62 passed in 7.18s | tests/test_base_store.py | 115a0dd + local |
| EV-052 | 2026-12-26 | Full regression | `.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider -W error -ra` | 1,379 passed in 61.85s | tests/ | 115a0dd + local |
| EV-053 | 2026-12-26 | P03-T02 | `.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider -W error -ra tests/test_vector_store.py --tb=short` | 98 passed in 1.63s | tests/test_vector_store.py | edcb613 + local |
| EV-054 | 2026-12-26 | Full regression | `.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider -W error -ra` | 1,477 passed in 26.31s | tests/ | edcb613 + local |
| EV-055 | 2026-12-26 | P03-T03 | `.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider -W error -ra tests/test_payload_store.py --tb=short` | 40 passed in 2.27s | tests/test_payload_store.py | 78c4ec0 + local |
| EV-056 | 2026-12-26 | Full regression | `.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider -W error -ra` | 1,517 passed in 21.57s | tests/ | 78c4ec0 + local |
| EV-057 | 2026-12-26 | P03-T04 | `.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider -W error -ra tests/test_metadata_store.py --tb=short` | 58 passed in 1.79s | tests/test_metadata_store.py | 712296f + local |
| EV-058 | 2026-12-26 | Full regression | `.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider -W error -ra` | 1,575 passed in 22.10s | tests/ | 712296f + local |
| EV-059 | 2026-12-26 | P03-T05 | `.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider -W error -ra tests/test_record_directory.py --tb=short` | 41 passed in 1.59s | tests/test_record_directory.py | e0a65c5 + local |
| EV-060 | 2026-12-26 | Full regression | `.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider -W error -ra` | 1,616 passed in 25.51s | tests/ | e0a65c5 + local |
| EV-061 | 2026-12-26 | P03-T06 | `.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider -W error -ra tests/test_memory_mapper.py --tb=short` | 37 passed in 1.88s | tests/test_memory_mapper.py | 5650b05 + local |
| EV-062 | 2026-12-26 | Full regression | `.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider -W error -ra` | 1,653 passed in 26.77s | tests/ | 5650b05 + local |
| EV-063 | 2026-12-26 | P03-T07 | `.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider -W error -ra tests/test_block_reader.py --tb=short` | 38 passed in 2.45s | tests/test_block_reader.py | 51c41e9 + local |
| EV-064 | 2026-12-26 | Full regression | `.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider -W error -ra` | 1,691 passed in 27.26s | tests/ | 51c41e9 + local |
| EV-065 | 2026-12-26 | P03-T08 | `.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider -W error -ra tests/test_storage_integration.py --tb=short` | 26 passed in 7.93s | tests/test_storage_integration.py | 42ad83c + local |
| EV-066 | 2026-12-26 | Full regression | `.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider -W error -ra` | 1,717 passed in 35.33s | tests/ | 42ad83c + local |
| EV-067 | 2026-12-26 | P03-T09 | `.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider -W error -ra tests/test_storage_benchmark.py --tb=short` | 5 passed in 5.16s | tests/test_storage_benchmark.py | c9ba157 + local |
| EV-068 | 2026-12-26 | Full regression | `.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider -W error -ra` | 1,722 passed in 54.32s | tests/ | c9ba157 + local |
| EV-069 | 2026-12-26 | P03 review | `.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider -W error -ra tests/test_base_store.py tests/test_vector_store.py tests/test_payload_store.py tests/test_metadata_store.py tests/test_record_directory.py tests/test_memory_mapper.py tests/test_block_reader.py tests/test_storage_integration.py tests/test_storage_benchmark.py` | 405 passed in 28.31s | tests/ | f633039 |
| EV-070 | 2026-12-26 | Full regression | `.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider -W error -ra` | 1,722 passed in 47.95s | tests/ | f633039 |
| EV-071 | 2026-12-27 | P04-T01 | `.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider -W error -ra tests/test_catalog_manager.py --tb=short` | 73 passed in 9.92s | tests/test_catalog_manager.py | 2aa2aab + local |
| EV-072 | 2026-12-27 | Full regression | `.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider -W error -ra` | 1,795 passed in 91.23s | tests/ | 2aa2aab + local |
| EV-073 | 2026-12-28 | P04-T01–T02 | `.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider -W error -ra tests/test_manifest_manager.py tests/test_catalog_manager.py --tb=short` | 192 passed in 13.87s | tests/test_manifest_manager.py, tests/test_catalog_manager.py | 9ee9e89 + local |
| EV-074 | 2026-12-28 | Full regression | `.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider -W error -ra` | 1,914 passed in 95.87s | tests/ | 9ee9e89 + local |
| EV-075 | 2026-12-28 | P04-T01–T02 prerequisites | `.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider -W error -ra tests/test_manifest_manager.py tests/test_catalog_manager.py --tb=short` | 192 passed in 16.08s | tests/test_manifest_manager.py, tests/test_catalog_manager.py | ce99bb7 |
| EV-076 | 2026-12-28 | P04-T03 | `.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider -W error -ra tests/test_database.py --tb=short` | 44 passed in 15.16s | tests/test_database.py | ce99bb7 + local |
| EV-077 | 2026-12-28 | Full regression | `.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider -W error -ra` | 1,958 passed in 103.88s | tests/ | ce99bb7 + local |
| EV-078 | 2026-12-28 | P04-T03–T04 | `.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider -W error -ra tests/test_collection.py tests/test_database.py --tb=short` | 83 passed in 34.51s | tests/test_collection.py, tests/test_database.py | 62b383a + local |
| EV-079 | 2026-12-28 | Full regression | `.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider -W error -ra` | 1,997 passed in 134.89s | tests/ | 62b383a + local |
| EV-080 | 2026-12-28 | P04-T05 | `.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider -W error -ra tests/test_catalog_collection_integration.py --tb=short` | 36 passed in 21.14s | tests/test_catalog_collection_integration.py | 281f81c + local |
| EV-081 | 2026-12-28 | Full regression | `.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider -W error -ra` | 2,033 passed in 146.12s | tests/ | 281f81c + local |
| EV-082 | 2026-12-28 | P04 review | `.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider -W error -ra tests/test_catalog_manager.py tests/test_manifest_manager.py tests/test_database.py tests/test_collection.py tests/test_catalog_collection_integration.py` | 311 passed in 63.74s | tests/ | 840cb94 |
| EV-083 | 2026-12-28 | Full regression | `.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider -W error -ra` | 2,033 passed in 365.67s | tests/ | 840cb94 |
| EV-084 | 2026-12-29 | P05-T01 | `.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider -W error -ra tests/test_manifest_publication.py tests/test_manifest_manager.py tests/test_catalog_manager.py --tb=short -x` | 227 passed in 48.71s | tests/ | 73cd2a7 + local |
| EV-085 | 2026-12-29 | Full regression | `.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider -W error -ra` | 2,068 passed in 163.70s | tests/ | 73cd2a7 + local |
| EV-086 | 2026-12-29 | P05-T02 | `.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider -W error -ra tests/test_commit_manager.py -x --tb=short` | 35 passed in 18.01s | tests/ | 7e49214 + local |
| EV-087 | 2026-12-29 | Full regression | `.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider -W error -ra` | 2,103 passed in 124.09s | tests/ | 7e49214 + local |

EV-005 also resolved the editable package to `vectorforge/__init__.py` from outside the repository.

```powershell
$python = (Resolve-Path .\.venv-p01\Scripts\python.exe).Path
Push-Location $env:TEMP
& $python -I -c "import vectorforge, vectorforge.core.enums; print(vectorforge.__file__)"
Pop-Location
```

Test results should include counts, failure details and whether the test covered the applicable contract. For numerical accuracy, use independently calculated fixtures. For recovery, record injection point, observed outcome and committed state. For persistence, record whether index retraining was avoided. Attach or link logs from the repository, excluding secrets and private documents.

### P01-T09 acceptance evidence (EV-029)

Windows, Python 3.13.7, NumPy 2.5.5, pytest 9.2.0. The original 757 cases passed before changes. Four additional module imports and 28 workflow cases bring the suite to 789. Focused runs overlap the full run. The repeated batch check now verifies ordering and independent buffers across calls.

| Scenario | Representative test functions in tests/test_core.py |
|---|---|
| P01-UT01 | `test_package_import`, `test_canonical_members` |
| P01-UT02 | `test_phase1_schema_pair` |
| P01-UT03 | `test_validate_schema_invalid_dimensions` |
| P01-UT04 | `test_record_id`, `test_record_bad_id_first` |
| P01-UT05 | `test_record_bad_embedding`, `test_validate_query_invalid_vector` |
| P01-UT06 | `test_record_nonfinite_overflow`, `test_phase1_rounding` |
| P01-UT07 | `test_record_cosine_nonzero_extremes`, `test_phase1_vector_contract` |
| P01-UT08 | `test_record_zero_after_conversion`, `test_validate_query_zero` |
| P01-UT09 | `test_record_payload_exact`, `test_validate_batch_document_ownership` |
| P01-UT10 | `test_record_bad_metadata`, `test_record_metadata_cycles_and_depth` |
| P01-UT11 | `test_record_payload_limit`, `test_record_metadata_limit`, `test_phase1_config_limits` |
| P01-UT12 | `test_validate_batch_duplicates`, `test_validate_batch_conflicts`, `test_phase1_batch_retry` |
| P01-UT13 | `test_validate_query_positive_int`, `test_phase1_schema_pair` |
| P01-UT14 | `test_config_full_file_and_precedence`, `test_config_unknown_keys`, `test_phase1_config_limits` |
| P01-UT15 | `test_record_array_ownership`, `test_phase1_rounding` |

No production defect surfaced. This run verifies requirements on the current editable installation. A fresh install, other interpreter and OS combinations, and line or branch coverage were not evaluated. The representation experiment and phase review remain pending.

### P02-T01 file access contract

[BinaryFile](vectorforge/storage/binary_file.py) owns an unbuffered standard-library FileIO handle. Use a context manager with `BinaryFile.create(path)` for exclusive creation or `BinaryFile.open(path, writable=True)` for an existing file. Opening defaults to read-only and never truncates. Callers supply regular file paths and existing parents. No collection schema, layout or index dependencies.

- `size()` uses descriptor metadata. `read_exact(offset, size)` permits empty reads through EOF and raises CorruptStorageError for unavailable required bytes. An ordinary OS failure raises StorageError with its cause. Bad inputs raise ValidationError. Offsets, lengths and range ends must fit nonnegative signed 64-bit positions. Booleans are rejected.
- `write_all(offset, data)` accepts bytes, bytearray and C-contiguous memoryviews. Writes may extend from EOF or earlier. Gaps require explicit `truncate(size)`. `append(data)` returns the prior EOF, including for empty writes. Only writable handles allow writes, resizing and synchronization.
- Retry interrupted transfers and advance only by bytes actually transferred. Zero progress fails. Writes use views over the caller's buffer. Reads bound each request to 8 MiB and materialize the requested result. `close()` is idempotent after success. An interrupted close is surfaced without blindly retrying a potentially reused descriptor.
- `flush()` flushes the stream. `flush_and_sync()` also calls os.fsync. Closing does not request synchronization. Windows uses the file descriptor commit operation and Linux uses fsync. Both depend on filesystem and device guarantees. No directory sync, atomic publication or crash recovery is provided. Windows tests included a real file synchronization. Linux and power-loss behavior are unverified.
- The owner must serialize access. Seek plus transfer and size plus append are not atomic. An I/O error may leave a written prefix. Extension behavior and maximum usable offsets depend on the filesystem. No public insertion or durability guarantee follows from these primitives.

EV-037–039 used Windows, the repository .venv and `$env:MPLCONFIGDIR = Join-Path $env:TEMP 'vf-mpl-cache'`. The initial 45 focused cases passed in 1.75s. After refining read buffering and adding partial-failure and interrupted-close cases, all 47 passed. Tests use temporary files and injected short transfers and OS failures. The combined suite includes both focused runs.

### P02-T02 file header contract

[FileHeaderCodec](vectorforge/storage/file_header.py) uses the exact v1 layout in DESIGN.md §5.2. FileHeader is frozen. FileKind fixes the element width. Dimensions are positive uint32 for vectors and centroids and zero otherwise. Generation accepts the full uint64 range because §5.2 reserves no value. The codec uses canonical UUID bytes and little-endian integers. Counts and lengths stay outside the header.

- encode and decode operate on one 64-byte prefix. Invalid caller fields raise ValidationError. Wrong versions raise UnsupportedFormatError. Malformed bytes and identity mismatches raise CorruptStorageError.
- read uses BinaryFile.read_exact at byte zero and validates kind, dimensions, generation and collection UUID against a trusted FileHeader. write_new requires an empty file and never rewrites an existing prefix. The caller owns synchronization, exclusive access and closure. Direct raw writes cannot be prevented by the codec.
- EV-040 and EV-041 ran on Windows with the REP-001 Matplotlib cache setting. Literal hex fixtures cover all seven kinds independently of struct. Tests include every truncated prefix length, nonzero reserved bytes, field boundaries, identity failures, and a temporary file with trailing body bytes.
- No checksums, body length validation, generation selection or manifest handling. Structurally valid changes can evade detection without independent expected identity. Linux execution remains unverified.

### P02-T03 directory entry contract

[RecordCodec](vectorforge/storage/record_codec.py) encodes and decodes one immutable RecordLocation using `<QQQQQQI12s` (64 bytes). RecordFlags assigns bits 0, 1 and 2 to tombstone, payload and metadata respectively. Unknown bits and nonzero reserved bytes are rejected. Bad caller values raise ValidationError. Malformed disk bytes raise CorruptStorageError.

- Missing fields require zero offset and length. Present fields start at or beyond byte 64. Empty payloads retain the presence flag and append position. A JSON object occupies at least two bytes. Offset plus length must fit uint64.
- The UINT64_MAX row sentinel requires flags=1 with all optional spans zero. Both directions reject tombstones by default. Explicit allow_tombstone=True permits format inspection only. No deletion or directory operations are implemented.
- directory_offset checks that the full entry after the header fits BinaryFile's signed 64-bit range. Encoded uint64 spans still require physical and committed bounds checks before access. Row ownership, actual JSON content, current append positions and manifest validation require later components.
- EV-042 and EV-043 ran on Windows with the REP-001 Matplotlib cache setting. Independent hexadecimal fixtures cover absent, empty, populated and tombstone entries. Temporary-file tests exercised BinaryFile and FileHeaderCodec. Linux execution remains unverified.

### P02-T04 corruption and failure evidence

[Corruption tests](tests/test_binary_corruption.py) supplement the individual suites for BinaryFile, FileHeaderCodec and RecordCodec. EV-044 and EV-045 ran on Windows with the REP-001 Matplotlib cache setting. The complete run includes all 117 new cases and 1,182 existing cases.

- Independent literal bytes represent a directory header followed by two entries. Temporary files exercise bad magic, unsupported version, size, kind, dimensions, element width, generation, UUID and reserved bytes. Valid but unexpected file roles fail external identity validation.
- Required reads cover partial headers, missing entries and every truncation of the second entry. Field mutations exercise unknown flags, inconsistent spans, header overlap, uint64 overflow, tombstones and reserved bytes. Failed reads and validation preserve the original bytes even through writable handles.
- Tests exercise missing files, simulated permission denial, read-only mutations and signed file range overflow. Injected interruptions after partial transfers resume at the correct byte. Unexpected EOF, ordinary OS failures, unsupported formats and invalid requests retain distinct exception categories. A simulated full disk after 17 bytes leaves a partial append. The existing prefix survives and a required read rejects the incomplete entry.
- No implementation defect was reproduced. No production correction, format change or weakened test was needed. A single bit changing ID 42 to 43 passes structural checks. No checksums, independent ID reference, manifest validation, rollback, crash recovery or physical device fault testing are implied. Linux execution remains unverified.

### P03-T01 shared file lifecycle

[BaseStore](vectorforge/storage/base_store.py) is a concrete internal collaborator. Its constructor accepts a relative file path and keyword-only config, schema, file_kind and generation. It validates EngineConfig and CollectionSchema, limits kinds to the four primary files and builds the expected FileHeader from the UUID, kind, generation and applicable dimensions. Only vector files carry dimensions. Other model provenance and metric checks remain outside the v1 binary header.

- Use `with store.create()` for exclusive header-only initialization or `with store.open(committed_size=..., writable=False)` for an existing file. Paths resolve inside the configured data root. The owner supplies a stable directory tree, distinct filenames and existing parents. Resolution cannot protect against concurrent filesystem substitution. The store owns the handle and closes it on initialization failure or context exit. It never deletes or repairs a failed creation.
- `header`, `closed`, `writable`, `committed_size` and `physical_size()` distinguish identity, access mode, visible end and actual length. The caller supplies a trusted absolute byte limit including the 64-byte prefix. Fixed-width committed bodies require whole units. The creation limit is 64. A short file is corruption. A longer file permits reads of the committed prefix only and blocks append until externally reconciled.
- `read_exact(offset, size)` checks absolute body bounds before I/O. `append(data)` accepts already encoded blocks and returns the physical offset. Failed transfers block further append in that session. Neither append, flush, flush_and_sync nor close advances visibility. Reopening with a trusted new limit enables later reads. No manifest publication, ownership locks, recovery or collection insertion.
- Invalid arguments raise ValidationError. Lifecycle and write restrictions raise StorageError. BinaryFile and FileHeaderCodec preserve specific I/O, unsupported version and corruption failures. A single owner must serialize handle access. Tests use explicit limits, temporary files and injected failures on Windows. Linux and crash behavior remain unverified.
- Future collaborators supply complete encoded blocks. VectorStore owns Float32 row handling, PayloadStore owns UTF-8 text, MetadataStore owns strict JSON and RecordDirectory owns RecordCodec entry conversion and ID-to-row mappings. None are implemented here. IO-001 measured 25 transfers instead of 100,000 for 4,096-entry directory blocks. This motivates one BinaryFile transfer per block, with batch tuning left to callers. No BaseStore performance measurement is claimed.

EV-051 and EV-052 used the IO-001 Matplotlib cache setting. The full run includes the 62 focused cases and all 1,317 prior tests.

### P03-T02 vector file contract

[VectorStore](vectorforge/storage/vector_store.py) composes BaseStore for one data-root-relative vectors.vf file. The v1 header is immutable. Body rows contain only D consecutive little-endian Float32 values. A row occupies 4D bytes and starts at 64 + row × 4D. Checked positions include the complete row end and use BinaryFile's signed 64-bit limit. No public IDs, payloads, metadata or per-row markers are stored here.

- create starts with zero visible rows. open requires a trusted committed_rows count and defaults to read-only. physical_size includes every byte, physical_rows counts complete physical rows, and committed_rows bounds visibility. Truncated committed data fails open. Partial or whole unexplained tails remain invisible and block append. Neither flush nor flush_and_sync publishes data.
- append returns the physical row. append_rows returns the first row or the next physical position for an empty batch. Both reuse a single BaseStore append per call. Sequences reuse the core embedding validator. Numeric matrices receive vectorized type, width, range, finite and metric checks before writing. Conversion preserves values subject to Float32 rounding. A compatible contiguous matrix is passed as a memoryview without a full copy. Callers must keep inputs stable.
- read_row and read_rows return read-only numerical results independent of file lifetime. All indices are checked before transfer. Adjacent requested rows are grouped up to config.block_rows, preserving order and duplicates. Persisted nonfinite data and cosine zero rows raise CorruptStorageError on access. Valid-looking bit changes cannot always be detected.
- IO-001 measured 512-byte cached reads of 100K records at 8,255.02 ms individually versus 141.15 ms with batches of 4,096. This motivates contiguous transfers. No VectorStore speed claim follows. Callers size append batches and result sets to fit memory. Bulk conversion can allocate a complete matrix. No mapping, block iterator, ID resolution, manifest publication, rollback or crash recovery. Windows tested, Linux unverified.

EV-053 and EV-054 used the IO-001 Matplotlib cache setting. The initial 92 cases passed in 2.73s. The final run includes six further schema and partial-append tests, the contiguous read fast path and all 1,379 previous cases.

### P03-T03 — PayloadStore

- BaseStore checks the immutable 64-byte header and pins the caller's committed byte length. Append and sync leave visibility unchanged. Only the requested range is read.
- The shared Phase 1 helper returns strict UTF-8 bytes for reuse. Both reads and writes enforce max_payload_bytes. Lowering this setting can restrict access to larger existing chunks.
- Absent text uses (0, 0). Empty text uses (absolute EOF, 0). No framing bytes are written. A future directory must supply correct ranges and flags. Strict decoding catches invalid UTF-8 but cannot identify incorrect ranges that still decode.
- IO-001 showed lower cached append times with batching. Each ordered batch is validated in memory before one transfer. Callers must bound total encoded bytes and item count. No text-specific speedup measured. An I/O failure can leave an unpublished tail requiring later recovery.
- EV-055–056 ran on Windows with MPLCONFIGDIR under TEMP. Fixtures verify exact bytes, Unicode preservation, read-only sessions, visibility, corruption and reopening. No collection commit or cross-platform durability claim.

### P03-T04 — MetadataStore

- BaseStore validates the immutable 64-byte metadata header and enforces a committed byte limit pinned at open. Flush and sync leave visibility unchanged.
- Phase 1 object validation precedes compact UTF-8 JSON serialization. Absent metadata uses (0, 0). An empty object occupies two bytes. The configured byte limit applies in both directions, so reducing it can prevent reads of older objects.
- Bounded reads reject malformed JSON, duplicate keys, non-object roots, lone surrogates and nonfinite numbers including exponent overflow. A valid substituted object or incorrect range containing valid JSON may escape detection.
- A batch uses one append after validation, following IO-001. Caller controls total batch memory. Failed transfers may leave invisible bytes requiring later recovery. No metadata performance claim.
- EV-057–058 ran on Windows with MPLCONFIGDIR under TEMP. Independent fixtures check header and body bytes, visibility, identity, truncation and nested data ownership.

### P03-T05 — RecordDirectory

- BaseStore pins 64 + 64 × entry_count bytes. Open validates identity and reconstructs committed ID-to-RecordLocation and row-to-ID dictionaries in directory order. RecordCodec enforces presence flags, reserved bytes and insertion-only records. An optional expected active count is checked after loading.
- DirectoryLimits supplies vector row count and absolute payload and metadata ends. Open requires committed limits. Append requires proposed nondecreasing limits. Only reopening with trusted counts makes staged entries visible. Pending ID and row sets guard against repeated writes. Flush and sync do not publish.
- Expected O(E) startup and map space for E committed entries, reading at most min(block_rows, 4096) entries per transfer. Expected O(1) lookup in either direction. Active row enumeration copies O(E) rows. A batch of B entries costs expected O(B) time and temporary space plus O(S) reservations for S staged entries.
- Callers must serialize writes, bound batches and supply consistent limits. Bounds cannot verify referenced content or detect all valid-looking corruption. No data files are scanned. Partial writes may leave a tail requiring later recovery. Tombstones, replacements and publication remain unsupported.
- EV-059–060 ran on Windows with MPLCONFIGDIR under TEMP. Includes independent corrupt fixtures, staged conflicts and four-file reopen tests.
- Local timing check only, temporary file with 10,000 entries, ID = 3 × row, no optional fields, seed 42 shuffled IDs, perf_counter_ns, one warm-up. Three cached open/rebuild runs took 97.5187, 93.5949 and 87.9761 ms. Summing all 10,000 resolved row numbers took 6.3261, 7.8616 and 6.6196 ms respectively. Each sum checked against 49,995,000. Includes Python loop overhead. No cold-disk or scaling inference.

### P03-T06 — MemoryMapper

- VectorStore validates the committed size and header. Internal stream accessors through BaseStore and BinaryFile let NumPy map that same read-only file at byte 64, shape (N, D), C-order <f4. Zero rows skip mapping. No numerical scan at open. The caller supplies a trusted snapshot count.
- Returned read-only copies survive close. A K-row request takes O(KD) time and output space with O(min(K, block_rows) × D) scratch. Single-row copies take O(D). Mapping setup uses constant application metadata and reserves virtual address space proportional to ND. The OS manages page faults, caching and eviction. MappingStats reports the requested mapping span including alignment prefix, excluding page rounding. RSS includes other process allocations.
- Refresh releases the current map and revalidates, closing on failure. NumPy lacks a public memmap close method. Explicit release uses the private _mmap handle, a compatibility dependency to retest on upgrades. File size is checked before each transfer. Serialize access and release readers before destructive resizing or replacing files. Windows may deny file changes while mapped. Concurrent POSIX truncation can still cause SIGBUS. Linux untested this session.
- EV-061–062 ran on Windows with MPLCONFIGDIR under TEMP. Tests include handle release and rename, ownership, refresh, tail exclusion, simulated size change and VectorStore comparisons.
- Local Windows check with NumPy 2.5.5, temporary 100,000 × 128 Float32 file, default_rng(42), 100 batches of 1,000 standard normal rows. Logical bytes 51,200,000. Mapping span and file each 51,200,064 bytes. psutil process RSS before open, after open and after first gather was 39,247,872 / 39,292,928 / 44,400,640 bytes. These samples do not isolate mapped pages. Repeating the same 1,024 random indices with block_rows 256 after one warm-up took 1.7796, 1.8533 and 1.9200 ms. Final result matched VectorStore exactly. No cold-cache or comparative speed claim.

### P03-T07 — BlockReader

- BlockReader borrows a caller-owned MemoryMapper and RecordDirectory. Collection UUID, generation and pinned vector count must match. The caller supplies a consistent snapshot and serializes access. Closing, reopening or refreshing either dependency invalidates the reader even for identical row counts. Existing read-only VectorBlock copies remain usable.
- iter_blocks scans a half-open range in ascending physical order. iter_candidates preserves input order and repetitions without a global seen set. Both skip rows without committed owners before vector I/O and return aligned int64 rows, uint64 IDs and Float32 vectors. Candidates are validated lazily, so errors may follow earlier valid results.
- Contiguous groups use read_range and other groups use read_rows. B = EngineConfig.block_rows (default 4,096). Expected time O(R + AD) for R inspected rows and A active occurrences of dimension D. Temporary working space O(BD + B) excluding the mapping, directory, input source and caller-retained blocks. No active-row snapshot or full candidate matrix is built.
- EV-063–064 ran on Windows with MPLCONFIGDIR under TEMP. A 16,401-row test checked both paths against the configured transfer limit. Linux untested this session.
- Local allocation check used the test snapshot with D=2, B=256 and all rows active. After one warm-up and two timed passes, a separate tracemalloc pass measured peak traced allocations during iteration only. At 4,096 and 32,768 rows, scans peaked at 28,656 and 26,500 bytes, reverse candidate gathers at 32,832 and 32,178 bytes. Scan times in ms were (5.1512, 4.6126) and (59.0795, 52.5112), gather times (9.7677, 6.1255) and (62.8613, 65.4403). Each first-column sum matched N(N-1)/2. These small cached checks exclude setup and do not measure RSS, OS paging or all native allocations.

### P03-T08 — Storage integration tests

- Real temporary four-file fixtures exercise Phase 1 validation, Phase 2 binary I/O and codecs, all four stores through BaseStore, MemoryMapper and BlockReader. Small fixtures independently pack all headers and bodies, including explicit JSON expectations. Two reopen cycles verify complete ID-based retrieval, Float32 conversion, Unicode and absent versus empty fields.
- Tests cover empty, individual and bulk writes, duplicate IDs, overlapping IDs across distinct UUIDs, incorrect identity and generation in each file, four truncations, five out-of-bounds directory fields, invisible suffixes, refresh invalidation and ordered gathers. A 10,003 × 128 fixture checks every row, ID and embedding in 256-row blocks with a final 19-row block. It checks text and metadata at both ends of every block.
- EV-065–066 ran on Windows with MPLCONFIGDIR under TEMP. File rename and unlink after normal and failed opens verified handle cleanup. Linux was unavailable in this session. No production defects observed or corrections required. Existing tests unchanged.
- Fixture-owned counts and byte lengths select visible prefixes. These tests establish no atomic publication, crash recovery, concurrent writer safety or performance guarantees. Structurally valid substitutions can still escape structural validation.

### Phase 3 completion review — SES-027

- [Phase 3 report](docs/phase_3_completion.md) records the nine tasks, architecture, file and visibility contracts, gate evidence, performance limitations and unassessed student checklist. All technical gate items passed. No production fix needed.
- EV-069 and EV-070 ran on Windows with MPLCONFIGDIR set to the vf-mpl-cache folder under TEMP. The 405 focused tests include 26 integration and 5 benchmark cases and are included in the full suite. All three README Python examples ran in order and produced the documented output.
- Verified STO-001 against its source digest and recomputed timing, throughput and memory summary medians from the recorded trials. Reuse open snapshots where compatible. Budget directory memory and resident pages separately. Private NumPy mapping cleanup, external lifetime coordination and undetectable valid-looking corruption remain limitations.
- P04-T01 is next. Public collections, manifest commits and recovery remain unimplemented. No assessment conducted.

### P04-T01 — Collection Catalog Manager

- CatalogManager(config).create() initializes a new root, collections/ and catalog.json. open() validates the whole snapshot before exposure. The v1 JSON object has format_version 1 and a collections mapping from exact case-sensitive names to canonical UUID strings. Only schema.json stores CollectionSchema fields, with enum values and ISO 8601 UTC timestamps. No name-derived paths. Symlinks and junctions at managed paths are rejected under a stable, trusted root.
- register(schema) requires caller-prepared and synchronized files already in the final UUID directory. It checks schema equality, indexes/, the initial manifest and all four header-only files under storage/generation_001. Reload checks referenced generation, binary identities and minimum sizes without scanning bodies. Manifest management and staging remain future work. No automatic orphan cleanup.
- Publication uses an exclusive same-directory temporary file, flush, file fsync, close, os.replace and parent fsync on POSIX. Pre-replace failures preserve the old file. A failed parent sync raises CommitUncertainError and invalidates the snapshot until reopen. Windows lacks portable parent directory fsync here. No power-loss guarantee, multiprocess lock or multi-file transaction.
- One process-local RLock serializes catalog operations. Ordinary lookups see the last loaded immutable schemas. Register and orphan reporting refresh from disk under lock. Review corrected a stale-handle orphan classification risk and invalidated snapshots after failed reloads. For C collections and bounded schema sizes, open is O(C), dictionary lookup expected O(1), sorted listing and sorted publication O(C log C), cached space O(C). Orphan reporting additionally scans directories and sorts findings.
- EV-071–072 ran on Windows with MPLCONFIGDIR under TEMP. Real Phase 3 files were used. Link detection and publication failures were simulated. POSIX directory sync remains untested. No Phase 4 work beyond T01.

### P04-T02 — Initial Manifest Manager

- ManifestManager(config=..., schema=...) uses an existing collections/<uuid>/ directory. create publishes CollectionManifest defaults exclusively under caller ownership. read, serialize, deserialize, validate, expected_lengths and publish_atomic share the exact nine-field v1 contract. Missing or corrupt state is never silently initialized.
- Empty state requires generation 1, sequence 0, zero counts, 64-byte stream lengths and null index. Insertion-only snapshots require equal row, active and entry counts. Counters exclude booleans and fit uint64. BinaryFile ends fit signed 63-bit positive offsets. Vector and directory ends are 64 + 4DN and 64 + 64E. Optional IVF identity must match the data commit and storage generation. No index files are opened. Revisit insertion-only constraints before adding lifecycle operations.
- CatalogManager now delegates manifest validation and length derivation. It still checks physical files and identities. Manifest publication checks forward, nonshrinking insertion-only transitions or unchanged data with a descriptor change. It never infers visibility from EOF or verifies that the caller staged and synchronized the referenced bytes.
- Shared _json_file.py rejects duplicate keys and invalid JSON constants, flushes and fsyncs a same-directory temporary file, closes it and calls os.replace. A definite failure preserves prior state and attempts temporary cleanup. An indeterminate replacement or failed parent sync raises CommitUncertainError. Further writes on that handle require a successful read and caller reconciliation. Linux uses parent directory fsync subject to filesystem support. Windows skips parent sync. No cross-file atomicity, power-loss guarantee, locking by the manifest primitive or automatic recovery.
- EV-073–074 on Windows used MPLCONFIGDIR under TEMP. 119 manifest and 73 catalog tests include real storage files, overflow boundaries, malformed state and injected pre/post-replacement failures. Native Linux durability remains untested. No P04-T03 work started.

### P04-T03 — VectorForge Database Controller

- Verified P04-T01 and T02 at 9ee9e89 and ce99bb7 with EV-075 covering catalog identity, duplicates, paths, orphans, initial manifest fields, checked lengths and atomic publication failures. VectorForge.open(path, config=...) uses an absolute data root and explicit path precedence. It initializes a new catalog or validates an existing one. A collections directory without a catalog is treated as corruption.
- The open descriptor for .vectorforge.lock holds a nonblocking byte lock on Windows or advisory flock on Linux. The file stays in place. Context exit, explicit close and failed open release the descriptor. A per-handle RLock serializes create, lookup, listing, orphan reporting and close. Use a stable local root, cooperative owners and close before fork.
- create_collection validates the schema and rejects name/UUID conflicts. A temporary root under collections/ preserves the UUID layout expected by ManifestManager. Publish schema, initialize and sync all four generation_001 headers, create the empty manifest and sync directories, then rename the UUID directory and register it last. Staging cleanup never removes a renamed collection. Report orphan paths explicitly via orphan_directories(). An uncertain publication closes the handle and requires reopening. No automatic recovery or transaction guarantee.
- create_collection and get_collection return frozen CollectionSchema descriptors. list_collections returns sorted names. For C collections of bounded schema size, opening takes O(C) time and space, cached lookup expected O(1), listing and sorted catalog publication O(C log C) time and O(C) space. Orphan reporting also enumerates and sorts findings.
- EV-075–077 ran on Windows with MPLCONFIGDIR under TEMP. A competing Python process was denied and OS ownership released after abrupt process exit. Linux flock and directory fsync remain untested. Windows lacks portable directory fsync. P04-T04 and public record operations remain unimplemented.

### P04-T04 — Collection Manager

- VectorForge.create_collection and get_collection now return Collection. Use .schema for the previous frozen descriptor. A new open verifies the persisted schema against the catalog, reads the manifest, pins its generation and bounds, and reconstructs RecordDirectory. MemoryMapper owns the validated VectorStore. BlockReader binds the mapper and directory. No public scan or write API was added.
- One live handle per UUID. A per-session RLock covers record assembly, count, statistics and close. Database operations acquire the database lock before collection locks. Reads do not call back into the database. Closing any alias closes that session. get_collection opens a fresh snapshot afterwards. ExitStack unwinds failed opens and closes collection resources before releasing database ownership. The manifest stays pinned until reopen.
- get validates the ID via the directory, raises RecordNotFoundError for unknown IDs and returns an owned VectorRecord. Frozen CollectionStats distinguishes committed bytes from physical file lengths across the four stores. Expected open time and directory space O(E) for E entries. Mapping spans O(ND) virtual bytes. Count and stats are O(1) in collection size. Expected retrieval time and output space O(D + P + M) for dimension D and requested payload and metadata bytes P and M. No full matrix copy.
- EV-078–079 ran on Windows with MPLCONFIGDIR under TEMP. 39 new cases plus 44 database cases cover independent nonempty fixtures, uncommitted tails, schema and file faults, generation selection, ownership, cleanup and shutdown during a read. The prior database layout test now passes .schema to ManifestManager. No native Linux run, production data commits, recovery or P04-T05 work.

### P04-T05 — Catalog and collection integration

- Test-owned fixtures use real stores to stage four records and explicitly select three via ManifestManager. Two collections with different dimensions (3 and 128), metrics and models share IDs, including zero and maximum uint64. Tests verify exact multilingual bytes, independent offsets, nested JSON, absent and empty values, shuffled directory entries, mapping and block visibility, repeated reopening and returned data ownership.
- Fault cases include missing directories, malformed catalog and manifest, identity and generation changes, truncation, references into invisible tails, duplicate identities and publication failures. Previously committed bytes are compared across failed operations. Completed but unregistered UUID directories remain available for inspection.
- Reproduced a failed first catalog replacement leaving an empty collections directory that caused CorruptStorageError on retry. CatalogManager.create now attempts nonrecursive removal only for a directory it just created on definite publication failure. The reproducer passed after correction. Additional tests preserve pre-existing layouts and uncertain outcomes. Cleanup can still fail on filesystem errors.
- EV-080 and EV-081 ran on Windows with MPLCONFIGDIR under TEMP. EV-081 includes the 36 new cases, the real subprocess ownership test and shutdown during an active collection read. WSL unavailable. No Linux or power-loss verification. Test fixture publication provides no public write path, transaction guarantee or recovery.
- Gate P04 evidence covers two populated collections coexisting and reopening, reference-platform ownership exclusion, schema immutability and explicit catalog corruption errors. Ready for Phase 4 completion review. Phase 5 remains unstarted.

### Phase 4 completion review — SES-033

[Completion report and unassessed checklist](docs/phase_4_completion.md). All five tasks verified. Windows ownership, independent 3D and 128D collections across reopen, immutable schemas and corrupt catalog rejection passed. All four README Python examples ran successfully. No new defect found. The T05 first-publication retry fix remains covered.

Catalog registration follows UUID directory preparation. Reads pin manifest bounds and shared sessions close before root release. Single-document replacement leaves coordinated writes and recovery pending. Windows lacks parent directory sync here. Linux and power-loss behavior were not verified in this run.

### P05-T01 — Manifest validation and atomic publication

Completed the task acceptance checks on Windows. The focused run included 35 new tests with real headers, independently packed records and simulated failures. Counter and transition rejection, exact and excess lengths, missing and truncated files, identity mismatches, invisible tails, index invalidation, reload, temporary cleanup and uncertain outcomes passed. EV-085 includes EV-084.

Changed vectorforge/catalog/manifest_manager.py and vectorforge/catalog/catalog_manager.py. Added tests/test_manifest_publication.py and [publication contract](docs/manifest_publication.md). Updated README.md and PROGRESS.md. No format or dependency change.

The caller must sync data before publish_synced. Validation checks four headers and minimum sizes without repair. Windows skips parent directory fsync. Linux and power-loss durability remain unverified. The Phase 5 gate remains open pending coordination, bulk insertion and recovery.

### P05-T02 — Commit Manager

Task criteria passed on Windows. Shared readers waited for complete publication, competing writers serialized and each nonempty batch advanced the sequence once. Tests verified exact offsets and flags, retrieval after restart, index invalidation, duplicate and invalid input rejection, empty input, failed append and sync, rollback failure, uncertain publication and post-publication refresh failure. EV-087 includes EV-086.

Added vectorforge/consistency/__init__.py, vectorforge/consistency/commit_manager.py, tests/test_commit_manager.py and [commit documentation](docs/commit_manager.md). Updated vectorforge/collection.py, README.md, docs/manifest_publication.md and PROGRESS.md.

The internal coordinator validates a complete in-memory batch and rebuilds directory state under the existing lock. Reject existing tails. Reconcile uncertain commits before retry. No public writes or automatic recovery yet. Windows lacks portable parent directory sync. Linux and power-loss behavior remain untested.

## 9. Benchmark evidence register

### IO-001 BinaryFile I/O experiment, 25 December 2026

[Experimental analysis](docs/decisions/file_io.md) · [Run metadata and results](benchmarks/results/file_io/20261225T095957779664Z/) · [Script](benchmarks/file_io.py)

```powershell
$env:MPLCONFIGDIR = Join-Path $env:TEMP 'vf-mpl-cache'
.\.venv\Scripts\python.exe -B -m benchmarks.file_io
```

Used the same Matplotlib cache setting for EV-046–047. After a 101-record smoke run, measured 1K, 10K and 100K records of 64, 512 and 1,536 bytes with seed 42. Batches of 1, 100, 1,000 and 4,096 where applicable. Warm-up per width followed by three measured passes per case on Windows 11 NTFS. All 468 passes verified exact data. Independently checked transfer counts, sync counts, byte totals, 156 summary medians, script digest and five chart files. Timed logical bytes totaled 13,330,944,000.

At 100K × 64 bytes, median sequential read time fell from 8,075.19 ms individually to 10.68 ms with batches of 4,096. At 100K × 512 bytes and 100-record append batches, median times were 1,690.25 ms with fsync every 100 records, 364.34 ms every 1,000 and 215.16 ms at the end. Each policy has a different synchronization boundary. Flush alone provides no durable barrier.

Start with 1,000-row contiguous transfers and evaluate 4,096 for long runs and 100 for wider reads. Keep synchronization tied to the required commit boundary. OS caching, high timing variability and one host limit generalization. RSS includes the harness. No cold-device, transactional or power-loss measurements. No Phase 3 implementation.


### REP-001 Vector representation experiment, 24 December 2026

[Raw results and plots](benchmarks/results/vector_representation/20261224T150109678070Z/) · [Analysis and decision](docs/decisions/vector_representation.md)

Ran the default matrix after a 100 and 1,000 row smoke experiment. Windows 11, i5-1334U, Python 3.13.7, NumPy 2.5.5, psutil 7.2.2 and Matplotlib 3.11.2. Reproduce with the benchmark extra in .venv. The same temporary Matplotlib cache was used for EV-031 to EV-033.

```powershell
$env:MPLCONFIGDIR = Join-Path $env:TEMP 'vf-mpl-cache'
.\.venv\Scripts\python.exe -B -m benchmarks.vector_representation
```

Three sizes (1K, 10K, 100K), 128 dimensions, three representations. Five fresh memory trials and ten timed repetitions after two warm-ups per workload. Checked all 126 summary medians against 630 timing samples, 45 memory records and nine precision rows. Verified script digest and eight PNGs.

| 100K medians | Logical MiB | RSS delta MiB | Creation ms | Native sequential ms | Native random ms |
|---|---:|---:|---:|---:|---:|
| Python list | 396.73 | 497.90 | 831.59 | 362.82 | 554.99 |
| Float64 | 97.66 | 97.66 | 106.32 | 27.84 | 178.46 |
| Float32 | 48.83 | 48.84 | 61.00 | 44.64 | 128.11 |

Retain Float32 for compact embeddings. Relative reconstruction error at 100K was 2.536 × 10⁻⁸. Lists and Float64 preserved the source. Float64 had the faster median native sequential scan at 100K, with high variability (68% CV). Timings share one worker per size and kind. Warm synthetic data on one machine cannot establish search quality or universal speed rankings. Sampled peaks may miss short allocations.


### VAL-002 Query and batch validation, 24 December 2026

Local Windows run on 8889519 with P01-T08 edits, Python 3.13.7 and NumPy 2.5.5. Synthetic cosine inputs, seed 42, one warm-up and three timed runs per case including output allocation and disposal. Input generation excluded. These measure validation only. Batch vectors have 128 dimensions.

| Case | Total ns per run | Mean ms per run | Items/s |
|---|---|---:|---:|
| 1000 queries D384 | 140406000, 140979400, 143846200 | 141.744 | 7055 |
| 1000 queries D128 | 145936000, 149867300, 144094700 | 146.633 | 6820 |
| Batch 100 | 9665700, 10423700, 11151000 | 10.413 | 9603 |
| Batch 10000 | 1116267400, 1143106500, 1165312300 | 1141.562 | 8760 |
| Batch 1000 | 115977100, 118383000, 110785500 | 115.049 | 8692 |
| 1000 individual records | 175258400, 170635400, 169831000 | 171.908 | 5817 |
| Batch 1000 with set | 117028100, 111499400, 122199000 | 116.909 | 8554 |
| Batch 1000 with callback | 112409500, 114210000, 120809400 | 115.810 | 8635 |
| Batch 1000 with text and metadata | 196625200, 196496900, 183283200 | 192.135 | 5205 |

<details>
<summary>VAL-002 PowerShell command</summary>

```powershell
.\.venv\Scripts\python.exe -B -I -c "
import platform,numpy as np
from time import perf_counter_ns
from vectorforge.core.validator import validate_batch,validate_record,validate_query,EngineConfig,CollectionSchema,DistanceMetric
print(platform.system(),platform.python_version(),np.__version__)
rng=np.random.default_rng(42)
def measure(name,f,n):
 f()
 times=[]
 for _ in range(3):
  t=perf_counter_ns()
  f()
  times.append(perf_counter_ns()-t)
 print(name,times,round(sum(times)/3000000,3),round(n*3e9/sum(times)))
for d in (384,128):
 s=CollectionSchema(name='docs',dimensions=d,metric=DistanceMetric.COSINE)
 x=rng.standard_normal((1000,d),dtype=np.float32)
 measure('query'+str(d),lambda:[validate_query(query_vector=v,schema=s,top_k=10) for v in x],1000)
kw=dict(schema=s,config=EngineConfig())
rows=[dict(vector_id=i,embedding=v) for i,v in enumerate(rng.standard_normal((10000,128),dtype=np.float32))]
for n in (100,10000,1000):
 r=rows[:n]
 measure(str(n),lambda:validate_batch(r,**kw),n)
measure('single',lambda:[validate_record(**a,**kw) for a in r],1000)
ids=set(range(10000,11000))
for lookup in (ids,ids.__contains__):
 measure('lookup',lambda:validate_batch(r,existing_ids=lookup,**kw),1000)
r=[dict(a,payload='chunk',metadata={'page':1}) for a in r]
measure('text',lambda:validate_batch(r,**kw),1000)
"
```

</details>


Engine benchmarks remain pending. VAL-001 is a local validation timing check on 2026-12-24 at 234bef9 plus SES-007 changes. Windows 11 build 26300, Intel64 family 6 model 186 stepping 3, Python 3.13.7, NumPy 2.5.5, single Python loop, default numerical library settings. Each measurement reuses one input after 50 warmups. Totals include the loop and 1,000 cosine record validations and constructions. One run per case, no search or storage. No performance conclusions drawn.

| D | Float32 ns | Float64 ns | Strided Float32 ns | Float32 with chunk and metadata ns |
|---|---:|---:|---:|---:|
| 128 | 154745000 | 178294500 | 162657200 | 250227300 |
| 384 | 172136600 | 189948300 | 169965300 | 191348500 |

<details>
<summary>VAL-001 PowerShell command</summary>

```powershell
.\.venv\Scripts\python.exe -B -I -c "
import numpy as np, platform, sys
from time import perf_counter_ns
from vectorforge.core.validator import validate_record
from vectorforge.core.config import EngineConfig
from vectorforge.core.models import CollectionSchema
from vectorforge.core.enums import DistanceMetric
print(platform.platform(), platform.processor(), sys.version, np.__version__)
config = EngineConfig()
rng = np.random.default_rng(42)
for d in (128,384):
    schema = CollectionSchema(name='bench', dimensions=d, metric=DistanceMetric.COSINE)
    a = rng.standard_normal(2*d).astype(np.float32)
    for x, extra in [(a[:d], {}), (a[:d].astype(float), {}), (a[::2], {}), (a[:d], dict(payload='chunk', metadata={'pages':[1,2]}))]:
        for i in range(1050):
            if i == 50: start = perf_counter_ns()
            validate_record(vector_id=i, embedding=x, schema=schema, config=config, **extra)
        print(d, perf_counter_ns()-start)
"
```

</details>

| Dataset | N | D | Exact baseline | IVF experiment | Raw run ID / result path |
|---|---:|---:|---|---|---|
| Synthetic small | 1,000 | 128 | Not verified | Not verified | — |
| Synthetic medium | 10,000 | 128 | Not verified | Not verified | — |
| Synthetic large | 100,000 | 128 | Not verified | Not verified | — |
| Real document embeddings | TBD | Model-dependent | Not verified | Not verified | — |
| Million scale (stretch) | 1,000,000 | 128+ | Not verified | Not verified | — |

| Run ID | Date | Config / seed | Recall@K | Mean / p95 latency | Build time | Memory | Speedup | Raw results / plot path |
|---|---|---|---|---|---|---|---|---|
| — | — | — | — | — | — | — | — | — |

For every run record machine and OS, Python/NumPy/BLAS, thread count, dataset/query seeds, metric, K, nlist, nprobe, cache conditions, inclusion flags, fallback counts, timing boundaries and units. Compare same queries against optimized exact search; label empirical limitations. No guessed performance metrics.

### STO-001 Physical storage benchmark, 26 December 2026

[Method, reproduction commands and analysis](docs/storage_benchmark.md) · [Evidence](benchmarks/results/storage/)

- Executed benchmarks.storage, benchmarks.storage_memory and benchmarks.storage_report with .venv on Windows 11, NTFS, i5-1334U, Python 3.13.7 and NumPy 2.5.5. Used the IO-001 Matplotlib cache setting for plots and EV-067–068. Seed 42, 1k/10k/100k × 128D/384D, three trials, 54 verified four-file writes, 846 trial rows, 282 summaries and 18 paired clean-process memory observations. Main elapsed 665.58 s.
- 100k synced write median seconds for individual / 256 / 4,096 were 61.708 / 7.970 / 6.941 (128D) and 69.461 / 8.273 / 7.760 (384D). One final sync per file. Start at 4,096 for bulk loading. Metadata dominated bulk time. Complete random record median latency was 216.25 / 267.25 µs.
- At 100k, four files totaled 96,105,505 / 198,505,505 bytes. Directory reconstruction took 1.586 / 1.700 s and retained about 32.08 MB traced at either width. Mapping initialization took 1.76 / 2.33 ms. Clean-worker scan RSS sampled peaks were 126.31 / 230.57 MB. Reuse validated snapshots while respecting lifecycle and memory constraints.
- With 100k rows, 4,096-row sequential scans delivered 372k / 197k vectors per second. Try 256 for 384D scans, 1,024 / 256 for scattered candidates. These are storage-only starting points. Mapped reads did not consistently win. See trial data for mean, median, P95 and throughput.
- Warm OS cache, local Windows host, synthetic dense inputs, limited repetitions, no million-row run, no actual search or clustering. Explicit fixture boundaries provide no atomic publication or recovery. No production changes.
- Gate evidence covers four-file association, byte offsets, multibyte text and nonsequential IDs (EV-065), empty and large block access (EV-063/065), layout and performance evidence (EV-065, STO-001). No missing mandatory technical scenario identified. P03-T09 and phase sign-off remain subject to review. No Phase 4 work started.

## 10. Architecture decisions and deviations

The following are baseline design decisions inherited from DESIGN.md, not claims of tested optimality. Review them during the relevant implementation phase. New or changed decisions require student approval and an explicit reference to the affected design/plan section.

| Decision ID | Topic | Current baseline | Validation task(s) | Status |
|---|---|---|---|---|
| DEC-001 | Language | Python + NumPy; C++ only after profiling and approval | P01-T10, P06-T07, optional P11-T11 | Design baseline |
| DEC-002 | Data organization | Collection of compatible embeddings; actual chunk text and metadata optional | P01-T03/T07, P03-T08 | Design baseline |
| DEC-003 | Physical layout | Packed Float32 rows, distinct payload/metadata files, 64-byte headers/directory entries | P02-T02/T03, P03-T02–T09 | Design baseline |
| DEC-004 | Durability | Append-only writes and atomic manifest, single process | P05-T01–T07 | Design baseline |
| DEC-005 | Memory | Read-only memmap and bounded blocks | P03-T06/T07/T09 | Design baseline |
| DEC-006 | Algorithms | Exact three metrics; custom IVF/K-Means first | P06–P08 | Design baseline |
| DEC-007 | Ranking | Deterministic tie order by ascending vector ID | P06-T05/T06, P07-T05 | Design baseline |
| DEC-008 | Index consistency | Persist source generation/commit; stale ANN falls back to exact | P08-T07/T08, P09-T01–T07 | Design baseline |
| DEC-009 | Optional work | P10/P11 and optional application features do not block mandatory delivery | P12/P13 | Design baseline |
| DEC-010 | Model ownership (DESIGN §§4, 15) | Frozen, slotted, keyword-only dataclasses. Records and queries copy vectors into independent read-only Float32 buffers. Metadata and filter dictionaries are deep copies, editable by their owners. Compare arrays explicitly. | P01-T03, EV-006 | Approved in SES-003 |
| DEC-011 | Committed views (DESIGN §§4, 5.6) | Copy and protect the scalar index descriptor. Snapshots derive identity from schema and manifest and borrow read-only views. The future owner must keep backing data stable. | P01-T03, EV-006 | Approved in SES-003 |
| DEC-012 | Exception hierarchy (DESIGN §4.4) | Single inheritance from VectorForgeError. DuplicateIDError specializes ValidationError. StorageError covers corruption, unsupported formats and uncertain commits. Handle uncertain commits before generic storage failures. Preserve original causes with explicit chaining. StaleIndexError is internal and excluded from the 11 public exports. | P01-T04, EV-010 | Approved in SES-004 |
| DEC-013 | Engine configuration (DESIGN §15, P01-UT14) | Frozen EngineConfig defaults to Path("vectorforge_data"). Validate defaults, explicit UTF-8 JSON and programmatic overrides in order. Mappings replace selected fields. A full EngineConfig replaces all five. Reject unknown and duplicate keys and require positive Python integers. Preserve relative paths without creating directories. | P01-T05, EV-013 | Approved in SES-005 |
| DEC-014 | Schema validation (DESIGN §§4, 5, 15) | Preserve UUIDs including nil and exact case. Reject traversal components, separators, controls and surrounding whitespace in names. Require native integer dimensions 1 through 2^32−1, Float32 and metric enums, model identity for revisions and integer version 1. Return a frozen copy with a canonical UTC timestamp. Report the first failure via ValidationError. | P01-T06, EV-016 | Approved in SES-006 |
| DEC-015 | Record validation (DESIGN §§4.4, 5.4, 15) | Validate raw types before conversion. Preserve unnormalized Float32 values and test cosine squared norm in Float64. Count strict compact UTF-8 JSON bytes during traversal. VectorRecord owns the final copies. Standalone metadata validation returns a deep copy. | P01-T07, EV-020 | Approved in SES-007 |
| DEC-016 | Query and batch validation | Share embedding and record checks. Require positive native integers for K and probes and strict boolean flags. Reject well-formed filters as unsupported. Check all local records and duplicate IDs before active-ID lookup by set or callback. Return ordered independent copies only on full success. | P01-T08, EV-023 to EV-026 | Approved in SES-008 |
| DEC-017 | BinaryFile (DESIGN §5.7) | Exclusive creation, nontruncating open, explicit positional access and resizing, distinct unexpected EOF and OS errors, explicit synchronization. Caller serializes mutations. | P02-T01, EV-037 | SES-012 |
| DEC-018 | FileHeaderCodec (DESIGN §§5.2, 5.7) | Fixed v1 fields and kind-specific widths. Separate structural decoding from external identity checks. Initialize only empty files. | P02-T02, EV-040 and EV-041 | SES-013 |
| DEC-019 | RecordCodec (DESIGN §§5.4–5.5, 5.7) | Share structural validation across encoding and decoding. Separate unsigned representation limits from signed file positioning. Reject tombstones by default. | P02-T03, EV-042 and EV-043 | SES-014 |
| DEC-020 | BaseStore (DESIGN §§5.6–5.7, 6) | Compose one BinaryFile per session. Check external identity and fixed visibility limit. Keep append and synchronization separate from publication. | P03-T01, EV-051–052 | SES-018 |
| DEC-021 | VectorStore (DESIGN §§5.3, 5.7) | Separate committed visibility from physical rows. Stage packed little-endian numerical buffers and group adjacent reads without reordering. | P03-T02, EV-053–054 | SES-019 |
| DEC-022 | PayloadStore (DESIGN §§5.4, 5.7) | Return absolute UTF-8 byte spans and pin visibility at open. Batch encoded chunks into one append. | P03-T03, EV-055–056 | SES-020 |
| DEC-023 | MetadataStore (DESIGN §§5.4, 5.7) | Store compact JSON objects by absolute byte range. Reject ambiguous duplicate keys during decoding. | P03-T04, EV-057–058 | SES-021 |
| DEC-024 | RecordDirectory (DESIGN §§5.5, 5.7) | Rebuild both maps at open. Keep staged uniqueness checks separate from committed visibility. | P03-T05, EV-059–060 | SES-022 |
| DEC-025 | MemoryMapper (DESIGN §§5.3, 7) | Map the validated read-only stream and copy requested rows in bounded transfers. Release mapping before the file. | P03-T06, EV-061–062 | SES-023 |
| DEC-026 | BlockReader (DESIGN §§5.7, 7) | Resolve visible owners incrementally, preserve candidate occurrences and invalidate borrowed readers on session changes. | P03-T07, EV-063–064 | SES-024 |
| DEC-027 | Storage integration fixtures | Use explicit test-controlled boundaries and independent expected file bytes. Keep orchestration exclusively in tests. | P03-T08, EV-065–066 | SES-025 |
| DEC-028 | Storage benchmarking | Rotate equivalent write conditions and separate clean-process RSS, tracing and timing. Recommendations leave engine defaults unchanged. | P03-T09, STO-001 | SES-026 |
| DEC-029 | Catalog registration (DESIGN §§5.6, 6.2) | Publish the minimal name-to-UUID registry last. Validate prepared artifacts and report orphan directories without deleting them. | P04-T01, EV-071–072 | SES-028 |
| DEC-030 | Manifest lifecycle (DESIGN §§5.6, 6.2–6.3) | Share strict JSON and atomic replacement, derive committed ends from validated state, keep physical checks and coordination external. | P04-T02, EV-073–074 | SES-029 |
| DEC-031 | Database ownership and creation (DESIGN §§6.1, 6.2, 11) | Hold an OS lock for the database lifetime. Stage on the same filesystem, register last and expose frozen schema descriptors for now. | P04-T03, EV-075–077 | SES-030 |
| DEC-032 | Collection read sessions (DESIGN §§5.7, 6.1, 11) | Share one manifest-pinned read handle per UUID and return independent records. Reuse the mapper-owned VectorStore. | P04-T04, EV-078–079 | SES-031 |
| DEC-033 | First catalog publication | Preserve existing and uncertain layouts. On definite failure only attempt to remove the current attempt’s newly created empty directory. | P04-T05, EV-080–081 | SES-032 |
| DEC-034 | Manifest boundaries | Share physical checks with the catalog. Require index removal on insertion. Preserve the Phase 4 JSON primitive for independently checked callers. | P05-T01, EV-084–085 | SES-034 |
| DEC-035 | Batch visibility | Release readers before resizing, sync four stores before publication, refresh under the same lock. Only truncate after confirming the old manifest. | P05-T02, EV-086–087 | SES-035 |

### New decision template

```text
Decision ID:
Date / task ID:
Existing design reference:
Problem and observed evidence:
Proposed choice:
Alternatives considered:
Correctness, complexity and compatibility impact:
Tests / experiment needed:
Student approval:
Files / documentation changed:
Outcome / evidence:
```

## 11. Blockers, issues and technical debt

Initial conditions resolved in SES-002. Use the virtual environment executable because the WindowsApps python command failed during inspection.

| Issue ID | Task / scope | Issue or dependency | Severity | Status | Next action |
|---|---|---|---|---|---|
| ISS-001 | P01 | Repository and environment inspected | Entry condition | CLOSED | SES-002 |
| ISS-002 | P01 | Student confirmed option 1 | Entry condition | CLOSED | SES-002 |
| ISS-003 | P01 | Student approved T01 and T02 | Entry condition | CLOSED | SES-002 |
| ISS-004 | P01-T11 | Isolated pytest collection cannot import repository-local benchmarks when the extra is installed | Low | DOCUMENTED | Run full tests from the root without -I. See [reproduction and future resolution](docs/phase_1_completion.md#limitations-and-technical-debt). |

Add verified defects or technical debt with task, repro steps, impact, responsible next action and resolution evidence. Do not silently mark a blocked task complete.

## 12. Session history and handoff

| Session ID | Date | Scope | Observed outcome | Files / tests / commit |
|---|---|---|---|---|
| SES-001 | 2026-12-23 | Planning/documentation | Four master documents prepared; 114-task progress register initialized; source implementation unverified | No project code/test/commit evidence |
| SES-002 | 2026-12-23 | P01-T01/T02 on main at 512c17e | Editable package and 12 identifiers across four StrEnum classes verified. Both TESTED pending review. No design deviations. | .gitignore, README.md, pyproject.toml, vectorforge/ and core/ initializers, core/enums.py, tests/test_core.py, PROGRESS.md. EV-001 to EV-005. No commit. |
| SES-003 | 2026-12-23 | P01-T03 on main at 2d9884d | T01/T02 accepted. Student approved T03 design and implementation. Nine models reviewed against DESIGN §§4 and 15. No storage imports or new dependencies. T03 TESTED pending acceptance. | vectorforge/core/models.py, tests/test_core.py, PROGRESS.md. EV-006 to EV-009. No new commit. |
| SES-004 | 2026-12-23 | P01-T04 on main at bad3259 | T03 accepted. Implemented 12 approved exceptions with a shared message constructor. T04 TESTED pending student review. No new dependencies. | vectorforge/core/exceptions.py, tests/test_core.py, PROGRESS.md. EV-010 to EV-012. No new commit. |
| SES-005 | 2026-12-23 | P01-T05 on main at b6b2231 | T04 accepted. Implemented EngineConfig, load_config and validate_config with existing ValidationError and StorageError. T05 TESTED pending student review. No new dependencies. | vectorforge/core/config.py, tests/test_core.py, PROGRESS.md. EV-013 to EV-015. No new commit. |
| SES-006 | 2026-12-24 | P01-T06 on main at d60b979 | T05 accepted. Implemented validate_schema with no catalog or storage access. T06 TESTED pending student review. | vectorforge/core/validator.py, tests/test_core.py, PROGRESS.md. EV-016 to EV-018. No new commit. |
| SES-007 | 2026-12-24 | P01-T07 on main at 234bef9 | T06 accepted. Implemented validate_record and validate_metadata. Extended the existing validator export assertion. T07 TESTED pending review. | vectorforge/core/validator.py, tests/test_core.py, PROGRESS.md. EV-019 to EV-022, VAL-001. No new commit. |
| SES-008 | 2026-12-24 | P01-T08 on main at 8889519 | T07 accepted. Implemented validate_query and validate_batch. Fixed a test that cleared a list shared across metric cases before final runs. T08 TESTED pending review. | vectorforge/core/validator.py, tests/test_core.py, PROGRESS.md. EV-023 to EV-026, VAL-002. No new commit. |
| SES-009 | 2026-12-24 | P01-T09 on main at fae06c9 | T08 accepted. Verified all 15 scenarios and added integration, rounding, ownership and failure recovery checks. T09 TESTED pending review. | tests/test_core.py, PROGRESS.md. EV-027 to EV-030. No new commit. |
| SES-010 | 2026-12-24 | P01-T10 on main at 43c9485 | T09 accepted. Completed REP-001. T10 TESTED pending review. | benchmarks/, docs/decisions/vector_representation.md, tests/test_vector_representation.py, pyproject.toml, PROGRESS.md. No new commit. |
| SES-011 | 2026-12-24 | P01-T11 on main at 835f8e3 | User authorized technical closure independently of future student assessment. All 11 technical tasks complete. No P02 implementation. | README.md, docs/phase_1_completion.md, PROGRESS.md. EV-034 to EV-036. No new commit. |
| SES-012 | 2026-12-25 | P02-T01 on main at f3f33d2 | Implemented and tested BinaryFile. No header or later phase work. | vectorforge/storage/__init__.py, vectorforge/storage/binary_file.py, tests/test_binary_file.py, PROGRESS.md. EV-037 to EV-039. No new commit. |
| SES-013 | 2026-12-25 | P02-T02 on main at 90c706a | T01 confirmed complete. Implemented and tested the exact v1 file header. T03 remains unstarted. | vectorforge/storage/file_header.py, tests/test_file_header.py, PROGRESS.md. EV-040 and EV-041. No new commit. |
| SES-014 | 2026-12-25 | P02-T03 on main at a3bbd9d | T02 confirmed complete. Implemented and tested the directory entry codec. T04 remains unstarted. | vectorforge/storage/record_codec.py, tests/test_record_codec.py, PROGRESS.md. EV-042 and EV-043. No new commit. |
| SES-015 | 2026-12-25 | P02-T04 on main at 5718cb5 | T03 confirmed complete. Added corruption and failure integration coverage. T05 remains unstarted. | tests/test_binary_corruption.py, PROGRESS.md. EV-044 and EV-045. No new commit. |
| SES-016 | 2026-12-25 | P02-T05 on main at 6d39a00 | T04 confirmed complete. IO-001 measured and verified. Technical gate evidence complete, review pending. | benchmarks/file_io.py, benchmark results, tests/test_file_io_benchmark.py, docs/decisions/file_io.md, PROGRESS.md. No new commit. |
| SES-017 | 2026-12-25 | Final P02 review on main at e6f52b6 | All five technical tasks accepted. No verified production defect or remaining technical blocker. P03 unstarted. | README.md, docs/phase_2_completion.md, PROGRESS.md. EV-048–050. No new commit. |
| SES-018 | 2026-12-26 | P03-T01 on main at 115a0dd | Implemented and tested BaseStore. No specialized store or later task started. | vectorforge/storage/base_store.py, tests/test_base_store.py, PROGRESS.md. EV-051–052. No new commit. |
| SES-019 | 2026-12-26 | P03-T02 on main at edcb613 | T01 confirmed complete. Implemented and tested VectorStore. No later task started. | vectorforge/storage/vector_store.py, tests/test_vector_store.py, PROGRESS.md. EV-053–054. No new commit. |
| SES-020 | 2026-12-26 | P03-T03 on main at 78c4ec0 | T02 confirmed complete. Implemented and tested PayloadStore. No later task started. | vectorforge/storage/payload_store.py, vectorforge/core/validator.py, tests/test_payload_store.py, PROGRESS.md. EV-055–056. No new commit. |
| SES-021 | 2026-12-26 | P03-T04 on main at 712296f | T03 confirmed complete. Implemented and tested MetadataStore only. | vectorforge/storage/metadata_store.py, tests/test_metadata_store.py, PROGRESS.md. EV-057–058. No new commit. |
| SES-022 | 2026-12-26 | P03-T05 on main at e0a65c5 | T04 confirmed complete. Implemented and tested RecordDirectory only. | vectorforge/storage/record_directory.py, tests/test_record_directory.py, PROGRESS.md. EV-059–060. No new commit. |
| SES-023 | 2026-12-26 | P03-T06 on main at 5650b05 | T05 confirmed complete. Implemented and tested MemoryMapper only. | memory package, storage stream accessors, tests/test_memory_mapper.py, PROGRESS.md. EV-061–062. No new commit. |
| SES-024 | 2026-12-26 | P03-T07 on main at 51c41e9 | T06 confirmed complete. Implemented and tested BlockReader only. | block_reader.py, memory_mapper.py, record_directory.py, tests/test_block_reader.py, PROGRESS.md. EV-063–064. No new commit. |
| SES-025 | 2026-12-26 | P03-T08 on main at 42ad83c | T07 confirmed complete. Added and ran storage integration tests only. | tests/test_storage_integration.py, PROGRESS.md. EV-065–066. No new commit. |
| SES-026 | 2026-12-26 | P03-T09 on main at c9ba157 | T08 confirmed complete. Executed and analyzed storage benchmark only. | benchmarks/storage*.py, benchmarks/results/storage/, docs/storage_benchmark.md, tests/test_storage_benchmark.py, PROGRESS.md. STO-001, EV-067–068. No new commit. |
| SES-027 | 2026-12-26 | Phase 3 completion review at f633039 | Verified T01–T09, STO-001, regression and README examples. Gate passed. | README.md, docs/phase_3_completion.md, PROGRESS.md. EV-069–070. No new commit or Phase 4 work. |
| SES-028 | 2026-12-27 | P04-T01 on main at 2aa2aab | Implemented and tested internal catalog primitives only. | vectorforge/catalog/{__init__,catalog_manager}.py, tests/test_catalog_manager.py, PROGRESS.md. EV-071–072. No new commit. |
| SES-029 | 2026-12-28 | P04-T02 on main at 9ee9e89 | Verified T01 and implemented initial manifest primitives. | vectorforge/catalog/{_json_file,catalog_manager,manifest_manager}.py, tests/test_manifest_manager.py, PROGRESS.md. EV-073–074. No new commit. |
| SES-030 | 2026-12-28 | P04-T03 on main at ce99bb7 | Verified prerequisites and implemented the database controller only. | vectorforge/database.py, vectorforge/__init__.py, tests/test_database.py, PROGRESS.md. EV-075–077. No new commit. |
| SES-031 | 2026-12-28 | P04-T04 on main at 62b383a | Completed read-only collection lifecycle and retrieval. | vectorforge/{collection,database}.py, tests/test_{collection,database}.py, PROGRESS.md. EV-078–079. No new commit. |
| SES-032 | 2026-12-28 | P04-T05 on main at 281f81c | Integration and first-catalog retry fix. | tests/test_catalog_collection_integration.py, vectorforge/catalog/catalog_manager.py, PROGRESS.md. EV-080–081. No new commit. |
| SES-033 | 2026-12-28 | Phase 4 review at 840cb94 | Verified all four gate criteria and closed P04. | README.md, docs/phase_4_completion.md, PROGRESS.md. EV-082–083. No new commit. |
| SES-034 | 2026-12-29 | P05-T01 | Validated storage-backed manifest publication and regression results. | EV-084–085, DEC-034. Changes local. |
| SES-035 | 2026-12-29 | P05-T02 | Verified internal insertion, failure handling and regression suite. | EV-086–087, DEC-035. Changes local. |

### Session update template (copy per session)

```text
Session ID / date:
Task IDs worked on:
Repository branch / starting commit:
Design approval and permitted assistance:
Files changed:
Implementation summary:
Design deviations (DEC IDs):
Tests run (commands and actual outcomes; EV IDs):
Benchmark runs (IDs / artifacts):
Issues or blockers (ISS IDs):
Tasks completed / reopened / deferred:
Updated counts and gate status:
Commit hash (only if actually committed):
Next task and prerequisite:
Student review:
```

### Current handoff

- P05-T02 complete. Next task P05-T03 — Bulk Writer, pending approval.
- See the [Phase 3 report](docs/phase_3_completion.md) for storage interfaces and STO-001. Structural validation cannot detect arbitrary bit changes.
- Pass raw mappings to preserve original input types. The internal coordinator checks committed IDs under the shared collection lock.
- Use both dev and benchmark extras for all 2,103 tests. Isolated collection limitation tracked in ISS-004.
- REP-001, IO-001 and STO-001 used synthetic data on Windows. Cached timings do not establish physical bandwidth. Python 3.12, Linux, power-loss behavior and search performance remain unverified.

## 13. Final submission readiness

- [ ] FR1–FR10 demonstrated and linked to actual evidence.
- [ ] All mandatory/core baseline acceptance gates passed.
- [ ] Tests executed and recorded; known failures or unsupported platforms disclosed.
- [ ] Benchmark results and parameter sweep plots backed by raw data at 1K, 10K, 100K, with D >= 128.
- [ ] Exact and approximate search, correct Top-K, disk persistence and stale-index safety demonstrated.
- [ ] Actual chunk text and metadata retrieved in practical demo.
- [ ] README install, execution, example and benchmark instructions verified.
- [ ] Architecture, implementation plan and progress updated for approved decisions.
- [ ] Public repository contains no private source documents, credentials or prohibited dependencies.
- [ ] Accessible demo video <= 10 minutes linked from README.
- [ ] Student can independently explain, justify and modify implementation.

**Release status:** Phases 1–4 technically complete. P05-T01 and P05-T02 complete. Public writes, recovery, search, search benchmarks and submission deliverables remain pending.

