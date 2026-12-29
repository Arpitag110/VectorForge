# P05-T01 — Manifest validation and atomic publication

The manifest chooses a visible prefix of each file. Physical EOF cannot do that job because a writer can append bytes before it publishes them. For example, a 2D collection with two physical rows has 80 vector bytes. A snapshot with one committed row exposes only the first 72 bytes including the header. The eight remaining bytes stay untouched. Readers pin one manifest and use its directory and row limits throughout a session.

## Calling contract

1. Under exclusive ownership, use the trusted immutable collection schema. Keep the same generation and stable paths throughout publication.
2. The caller must finish appends, flush buffers and fsync every affected data file before calling `ManifestManager.publish_synced(proposed)`. On any data sync failure, stop before publication. A successful size check cannot prove that dirty pages reached storage. The [Commit Manager](commit_manager.md) owns this ordering.
3. The manager validates the proposed nine-field v1 state, reads the current manifest, checks the transition and calls `validate_storage(proposed)`. It then invokes the shared JSON publisher. Return without an exception means the configured synchronization steps succeeded.
4. Use `read()` for the logical document and `validate_storage(state)` for physical verification. The latter returns excess byte counts keyed by FileKind. Zero means exact length. A positive count never grants visibility. No method here trims, repairs or refreshes open sessions.

The Phase 4 `publish_atomic` primitive remains available for callers that independently verify storage and for isolated JSON fixtures. It checks logical transitions only. Use **publish_synced** for new storage-backed writes. Initial catalog registration separately requires header-only files.

## Invariants

- Version 1 requires unsigned integral counters excluding booleans, a positive generation and equal vector, active and directory counts. The empty state is exactly the initial manifest. The optional IVF descriptor must match the storage generation and data sequence.
- An insertion adds rows and advances the data sequence by exactly one. Both variable-length ends are nondecreasing. A one-byte metadata increase cannot encode even an empty object. Submit `index=null` on every insertion. A descriptor supplied with changed data is rejected, even if relabeled with the new sequence.
- Index-only replacement preserves every data field and requires a newer index generation when replacing a different descriptor. Tracking previously retired generations and validating index contents belong to later index management.
- Each header must match the role, UUID, generation and expected dimensions. With D dimensions, N rows and E entries, minimum lengths are `64 + 4DN`, `64 + 64E` and the two explicit byte ends including headers. Ends must fit signed file positions. Missing or short files and mismatched identities raise CorruptStorageError. Unsupported formats remain distinct.
- Checks cover file boundaries and headers. They cannot establish that every directory reference, UTF-8 slice or numerical value is valid. The storage readers retain their own checks.

## Failure boundaries

Atomic replacement lets readers open a complete old or new document. Durability also depends on the persistence of data, JSON contents and the directory entry that names the new file.

| Observation | Outcome and action |
|---|---|
| Invalid proposal or incompatible storage | Reject before creating a temporary file. Inspect the proposed state or storage. |
| Temporary sibling creation, write, flush or fsync fails | StorageError. The old document remains published. Temporary cleanup is best effort. |
| Replacement fails with the temporary source still present | Definite failure under exclusive ownership. The old document remains authoritative. |
| Replacement raises and the source cannot be confirmed | CommitUncertainError. Replacement may already have occurred. |
| Replacement returns and parent sync fails | CommitUncertainError. The new name was installed but persistence across a crash is uncertain. |

After uncertainty the manager blocks further publication until a successful reload. Compare the observed snapshot with the intended state and validate storage before deciding what to do. Reload alone cannot prove survival of a future power loss. Never blindly repeat an insertion.

The publisher closes the flushed and fsynced temporary sibling before same-directory replacement. On Linux it requests parent-directory fsync. Filesystem and hardware support matter. Windows lacks a portable directory fsync in this implementation, so that step is skipped. Windows tests exercise actual file synchronization and replacement plus injected failure paths. They do not establish Linux or power-loss behavior.

For the fixed v1 layout validation opens four files, reads four headers and inspects four lengths. Time and auxiliary memory are O(1) in record count. JSON work is O(B) in manifest bytes. Sync latency depends on the filesystem. There is no record scan, transaction coordinator or automatic recovery in this task.
