# Phase 4 completion review — Database and Collection Management

28 December 2026 · main at `840cb94` · **Technically complete (5/5)**

The objective was to give one database owner a persistent namespace and let applications open isolated collections and read committed records. Public creation produces empty collections. Integration tests supply nonempty snapshots through the storage interfaces.

## Database architecture and initialization

```text
VectorForge.open(path, config=...)
  ├── root ownership → .vectorforge.lock
  ├── CatalogManager → catalog.json → name → UUID
  └── shared handles by UUID
       └── Collection → collections/<UUID>/
            ├── schema.json
            ├── ManifestManager → manifest.json
            ├── storage/generation_001/ (initial generation)
            └── indexes/ (empty at creation)
```

- **T01** — [CatalogManager](../vectorforge/catalog/catalog_manager.py) provides create, open, register, lookup, lookup_uuid, list_collections, collection_path and orphan_directories. The UTF-8 catalog contains `{"format_version":1,"collections":{}}` initially. Exact names map to canonical UUID strings. Only the UUID determines the collection folder. The schema remains authoritative for dimensions, metric, dtype, model identity and creation time.
- **T02** — [ManifestManager](../vectorforge/catalog/manifest_manager.py) provides create, read, validate, serialize, deserialize, expected_lengths and publish_atomic. A snapshot describes visibility within one generation.
- **T03** — [VectorForge](../vectorforge/database.py) resolves configuration and the root, acquires exclusive ownership, then opens the catalog or creates a fresh layout. An existing collections tree with a missing catalog fails closed. Opening validates registered schemas, manifests, file identities and minimum lengths. Directory entries are decoded when opening each collection. The controller provides create_collection, get_collection, list_collections, orphan_directories, close and context management.
- **T04** — [Collection](../vectorforge/collection.py) exposes immutable schema and identity, manifest, committed_rows, count(), stats(), get(vector_id), closed, close() and context management. CollectionStats distinguishes committed and physical bytes.
- **T05** — [Integration tests](../tests/test_catalog_collection_integration.py) exercise real stores, process ownership, failures and reopen behavior. Test orchestration stays outside production modules.

The controller coordinates creation. Catalog and manifest code share the [JSON publisher](../vectorforge/catalog/_json_file.py). Collection sessions compose Phase 3 readers. No storage component depends on the public controller or search algorithms.

## Creation and publication

1. Validate the frozen schema and reject duplicate names or UUIDs. Create a private staging tree under the collections directory.
2. Publish schema.json, create the generation and indexes directories, then create and sync four 64-byte header-only files. Publish the initial manifest and synchronize directories where supported.
3. Rename the prepared UUID folder into place. Register it in the catalog last, then open the shared handle. A handle failure after registration can leave a valid registered collection. Check the catalog before retrying.
4. Staging cleanup handles early interruptions. A failure after rename can leave an unregistered directory. Report it through `db.orphan_directories()` and preserve it for inspection.

Initial manifest

```json
{
  "format_version": 1,
  "storage_generation": 1,
  "commit_sequence": 0,
  "committed_vector_rows": 0,
  "active_vector_count": 0,
  "directory_entries": 0,
  "payload_committed_bytes": 64,
  "metadata_committed_bytes": 64,
  "index": null
}
```

Counters exclude booleans and must fit uint64. Generation is positive. Insertion-only snapshots require equal active, row and directory counts. Publication checks sequence progression and nonshrinking bounds within a generation. Index descriptors must match snapshot identity. Checked byte ends are `64 + 4DN` for N rows of D dimensions and `64 + 64E` for E directory entries. Both variable-length ends include the header. Short committed files are corrupt. Extra bytes grant no visibility.

Each JSON publication writes a temporary sibling, flushes, fsyncs, closes, replaces via `os.replace` and syncs the parent where supported. A definite pre-replacement failure preserves the old document and attempts temporary cleanup. Ambiguous replacement or a failed post-replacement directory sync raises `CommitUncertainError`. Re-read the manifest or reopen the catalog before deciding what happened. Database creation of a collection closes the database on uncertainty. Never retry blindly.

## Retrieval and lifetime

```text
Collection.get(ID) → pinned manifest + RecordDirectory (directory.vf)
  └── committed RecordLocation
       ├── row → MemoryMapper → VectorStore → vectors.vf
       ├── presence + slice → PayloadStore → payloads.vf
       └── presence + slice → MetadataStore → metadata.vf
                    ↓
       detached VectorRecord(embedding, payload, metadata)
```

Opening a session rechecks the schema, validates generation and UUID, rebuilds ID and row maps within committed bounds, and binds the mapper and BlockReader. A missing or tail-only ID raises `RecordNotFoundError`. The result owns a read-only Float32 copy. Strict UTF-8 preserves multilingual chunks, line breaks and emoji. Strict JSON decoding yields independent nested objects. Presence flags distinguish missing values from empty text and an empty dictionary.

The root lock uses Windows byte locking or POSIX flock. The lock file can persist after release. Close before forking. Database operations use a reentrant lock and acquire subordinate locks in controller-to-child order. A collection lock serializes reads against closure. Aliases share one session per UUID. Closing any alias ends that session and get_collection can reopen it. Identity stays readable after close. Closed data operations fail. ExitStack unwinds partial opens. Database shutdown waits for reads and closes children before releasing ownership.

## Verification

Windows, repository virtual environment, warnings treated as errors. See [EV-082 and EV-083](../PROGRESS.md) for commands.

| Run | Passed | Failed | Skipped | Elapsed |
|---|---:|---:|---:|---:|
| Four manager/controller suites and 36 integration cases | 311 | 0 | 0 | 63.74 s |
| Phases 1–4 including those cases | 2,033 | 0 | 0 | 365.67 s |

All four README Python examples also ran successfully.

| [Gate P04](../IMPLEMENTATION_PLAN.md) | Verification | Result |
|---|---|---|
| Different dimensions coexist and reopen | 3D cosine and 128D Euclidean fixtures reuse IDs across collections. Reopened reads preserve each embedding, chunk and metadata while hiding a fourth tail record. | Pass |
| Exclusive ownership on reference OS | Competing handles and processes, abrupt process exit and reacquisition on Windows | Pass |
| Immutable schema | Frozen schema and handle, validation of invalid inputs and changed identity on open | Pass |
| Corrupt catalog reported | Malformed JSON, incompatible versions, duplicate or inconsistent identities and missing registered paths rejected | Pass |

Additional tests cover malformed manifests, incompatible or truncated files, invalid directory slices, interruptions before registration, uncertain publication, initialization failure after mapping, close during a read and operations after closure. Invalid inputs raise validation errors. Missing and duplicate collection names have distinct exceptions. Corruption, unsupported formats and ordinary I/O failures remain distinguishable.

The review found no additional defect requiring a code change. T05 previously fixed a definite first catalog publication failure that left an empty collections directory blocking retry. The retry regression remains green. Cleanup is limited to the newly created empty directory on definite failure.

## Costs and readiness

For C collections with bounded schema sizes, catalog validation uses O(C) file checks and memory. Sorted listing and sorted catalog serialization cost O(C log C). Cached name and UUID lookup average O(1). Opening a collection takes O(E) directory work and heap space plus a logical 4DN-byte mapping. Resident pages depend on OS demand. Point lookup averages O(1) before copying and decoding O(D + P + M) data for P payload and M metadata bytes. Count and fixed-file statistics use constant work.

**Ready for P05-T01 — Manifest Validation and Publication.** The current primitive replaces one document. Phase 5 still needs coordinated data synchronization, public durable insertion and recovery. No atomic multi-file transaction is established. Pinned sessions need reopening to observe a new snapshot. The in-memory directory scales with record count. Structural validation cannot detect every plausible byte change.

Assume stable local paths and cooperating owners. External file resizing, hostile path races and concurrent writers are unsupported. Windows skips parent directory fsync. POSIX behavior was not exercised in this review. Simulated failures do not prove power-loss durability.

## Student checklist (unassessed)

- [ ] Trace root ownership, catalog initialization and release after a failed open.
- [ ] Explain how identical IDs remain isolated across UUID directories.
- [ ] Reconstruct the staging sequence and identify when an orphan becomes visible.
- [ ] Compute all four committed ends and explain why a longer file can be valid.
- [ ] Distinguish definite and uncertain publication failures and explain safe inspection.
- [ ] Trace one ID to its row, text and metadata including empty and absent fields.
- [ ] Explain pinned mappings, shared aliases, close ordering and the remaining Phase 5 work.
