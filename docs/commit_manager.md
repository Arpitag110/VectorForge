# P05-T02 — Internal Commit Manager

`CommitManager(collection).commit(records)` accepts a finite ordered iterable of VectorRecord objects or raw mappings. Use a one-element batch for a single record. The returned immutable CommitResult contains vector_ids in input order, inserted_count and commit_sequence. Empty input returns zero IDs at the current sequence. There are no public collection insertion methods in this task.

## Visibility and locking

The database owns one shared session per open collection UUID. Writers and readers take the same session RLock. The coordinator never calls back into the database. The lock survives reader replacement so a waiting alias cannot proceed using a different lock. Callers should supply ordinary data and avoid side effects during iteration.

```mermaid
sequenceDiagram
    participant C as CommitManager
    participant S as Shared session
    participant F as Four stores
    participant M as ManifestManager
    C->>S: Acquire lock
    C->>M: Read authoritative snapshot
    C->>S: Validate batch and committed ID membership
    C->>M: Verify four headers and exact old boundaries
    C->>S: Release read handles and mapping
    C->>F: Append vectors, text, JSON, then directory
    C->>F: Flush and fsync each file, close writers
    C->>M: Publish synced snapshot with sequence + 1
    M-->>C: Replacement and supported sync complete
    C->>S: Rebuild directory, mapping and block reader
    C->>S: Release lock
    C-->>C: Return acknowledgement
```

The coordinator compares the loaded manifest with the pinned session and refuses stale writers. Existing tails require separate recovery. The complete batch passes Phase 1 validation before writing, including duplicate IDs against the committed directory. The first new row is the old row count. The stores supply absolute byte spans. Presence flags use explicit absence checks so empty strings and empty objects survive. Each data commit clears the index descriptor.

The manifest is the visibility boundary. Appends leave committed prefixes intact. Publishing lengths before synchronizing the bytes could expose references to missing data after a crash. The [publication contract](manifest_publication.md) describes the temporary file, replacement and platform-specific sync steps. Readers on the shared session wait through refresh and observe the complete old or new snapshot.

## Failure decisions

| Failure | Response |
|---|---|
| Validation, stale session or pre-existing tail | No persistent writes. Resolve stale state or outstanding recovery before another write. |
| Append, data sync or definite publication failure | Close writers and re-read the manifest. Only when unchanged, validate the old prefixes, truncate this attempt’s excess bytes, sync changed files and rebind readers. Propagate the failure. |
| Rollback or reader restoration fails | Disable the session and raise StorageError. Inspect storage and recover before resuming. |
| Publication uncertain, or old state cannot be confirmed | Disable the session and raise CommitUncertainError. Keep all bytes. Reopen and reconcile the sequence and IDs before deciding what happened. |
| Publication succeeded but refresh failed | The new manifest remains authoritative. Report CommitUncertainError with publication context. Reopen to check the batch. Never automatically retry. |

Mappings are closed before any resizing, including rollback on Windows. Closing a failed session affects all its aliases. The code assumes stable files, one owning process and no independent writers. Process termination can leave tails. Reopening alone does not repair them. Windows skips parent directory fsync. Successful tests do not imply power-loss protection or general ACID transactions.

## Cost

For N previous entries, B input rows, D dimensions and J encoded text and metadata bytes, ordinary batch work takes O(BD + J) plus O(N + B) directory reconstruction for writer and refreshed reader sessions. Heap use is O(N + BD + J) including validated inputs and temporary encoding buffers. Mapped vector bytes use OS paging. Four data syncs, manifest sync and supported directory sync add filesystem-dependent latency. Rebuilding the directory makes repeated small commits expensive. Bounded bulk encoding, public insertion and automatic recovery remain separate tasks.
