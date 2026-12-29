# VectorForge

VectorForge is an educational project for the ACM Student Chapter IIT Roorkee. Its goal is a persistent vector search engine built from scratch in Python and NumPy.

**Phases 1–4 are technically complete.** VectorForge can create and reopen a database, register isolated collections and read committed records by ID. Each collection stores embeddings, original document chunks, JSON metadata and ID mappings in four files. A manifest defines the visible snapshot. The current public API creates empty collections. Tests supply nonempty snapshots. Durable public insertion, multi-file transactions, automatic crash recovery, search and indexing remain future work.

## Install from the repository root

Use Python 3.12 or newer. The core depends on NumPy. The `dev` extra installs pytest. Include `benchmark` for psutil, Matplotlib and the full test suite. Reuse an existing compatible virtual environment if available.

### Windows PowerShell

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev,benchmark]"
```

Use the launcher selector for your installed version. If activation is unavailable, replace `python` in the following commands with `.\.venv\Scripts\python.exe`.

### Linux and macOS

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e ".[dev,benchmark]"
```

## Create and reopen a database

Run this self-contained example in the activated Python interpreter. The temporary root is removed after both database sessions close. For persistent use, pass a dedicated directory such as `"./vectorforge_data"` to `VectorForge.open` and create each collection only once.

```python
from tempfile import TemporaryDirectory
from vectorforge import VectorForge

with TemporaryDirectory() as root:
    with VectorForge.open(root) as db:
        docs = db.create_collection(
            name="documents", dimensions=384, metric="cosine",
            embedding_model="example-model", embedding_model_version="v1",
        )
        db.create_collection("images", dimensions=128, metric="euclidean")
        identity = docs.collection_id

    with VectorForge.open(root) as db:
        print(db.list_collections())
        with db.get_collection("documents") as docs:
            assert docs.collection_id == identity
            print(docs.schema.dimensions, docs.count(), docs.stats().committed_bytes)
```

Expected output is `('documents', 'images')` followed by `384 0 256`. The four 64-byte headers account for the empty collection's committed storage.

- One database handle owns a root. Repeated lookups share a collection handle. Closing it closes all aliases. Call `get_collection` again to reopen. Database closure releases its collection handles.
- `collection.get(vector_id)` returns a detached `VectorRecord` for a committed ID and raises `RecordNotFoundError` for an unknown ID. See the [nonempty test fixture](tests/test_catalog_collection_integration.py) for the current read workflow.
- `db.orphan_directories()` reports unregistered directories without deleting them. See the [Phase 4 report](docs/phase_4_completion.md) for ownership, failure handling and filesystem limitations.

## Validate a document chunk and a query

Run this in the activated Python interpreter. These calls perform no storage writes.

```python
from vectorforge.core.config import load_config
from vectorforge.core.enums import DistanceMetric
from vectorforge.core.models import CollectionSchema
from vectorforge.core.validator import validate_batch, validate_query, validate_record, validate_schema

config = load_config(overrides={"default_top_k": 3})
schema = validate_schema(CollectionSchema(
    name="research", dimensions=3, metric=DistanceMetric.COSINE,
    embedding_model="example-model", embedding_model_version="v1",
))
chunk = {
    "vector_id": 10001,
    "embedding": [3.0, 4.0, 0.0],
    "payload": "Each vector represents one paragraph.",
    "metadata": {"document_id": "DOC001", "page": 12},
}
record = validate_record(**chunk, schema=schema, config=config)
batch = validate_batch([chunk], schema=schema, config=config)
query = validate_query(
    schema=schema, query_vector=[1.0, 2.0, 0.0],
    top_k=config.default_top_k, include_payload=True,
)
print(record.embedding.dtype, batch[0].payload, query.top_k)
```

Expected output is `float32 Each vector represents one paragraph. 3`. The query is ready for a future executor. The example does not insert or retrieve data.

- Pass raw values to validators before model construction. Embeddings become independent, read-only contiguous Float32 arrays. Validation preserves magnitude subject to Float32 rounding.
- Use `DistanceMetric.COSINE`, `EUCLIDEAN` or `DOT_PRODUCT`. Only cosine rejects vectors that become all zero. Keep model identity and revision compatible even when dimensions match.
- `load_config("settings.json", overrides={"block_rows": 512})` applies defaults, then a UTF-8 JSON object, then supplied overrides. Each layer must be valid. A complete `EngineConfig` replaces all settings. Defaults are `vectorforge_data`, 4,096 block rows, Top-K 10 and separate 1 MiB payload and metadata limits.
- Batch validation rejects duplicate IDs and accepts an optional active-ID set or callback. A successful call returns copies in input order.

## Write and verify a binary directory entry

This example creates a scratch file containing one 64-byte header and one 64-byte entry. It demonstrates a row reference without creating a vector store. The temporary directory is removed on exit.

```python
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from vectorforge.core.models import RecordLocation
from vectorforge.storage.binary_file import BinaryFile
from vectorforge.storage.file_header import FileHeader, FileHeaderCodec, FileKind
from vectorforge.storage.record_codec import RecordCodec

identity = FileHeader(file_kind=FileKind.DIRECTORY, collection_uuid=uuid4(), generation=1)
location = RecordLocation(vector_id=10001, vector_row=0)
with TemporaryDirectory() as scratch:
    path = Path(scratch) / "directory.vf"
    with BinaryFile.create(path) as file:
        FileHeaderCodec.write_new(file, identity)
        offset = file.append(RecordCodec.encode_directory(location))
        file.flush_and_sync()
    with BinaryFile.open(path) as file:
        header = FileHeaderCodec.read(file, identity)
        assert offset == RecordCodec.directory_offset(0) == 64
        assert RecordCodec.decode_directory(file.read_exact(offset, header.element_size)) == location
        assert file.size() == 128
```

Creation is exclusive. Opening defaults to read-only. Callers must serialize writes and explicitly request synchronization. Structural checks cannot detect all valid-looking byte changes. See the [Phase 2 report](docs/phase_2_completion.md) for the layouts, exception contracts and durability limits.

## Reopen a stored document chunk

This low-level storage example bypasses the database controller. Use only a scratch directory for this exercise.

Run this after the validation example in the same interpreter. It uses the validated `record` and `schema` and an empty temporary directory. Both optional fields are present in this example. The fixture explicitly selects the visibility bounds for one known record. Production readers must never infer a committed snapshot from physical file lengths.

```python
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory

from vectorforge.core.config import EngineConfig
from vectorforge.core.models import RecordLocation
from vectorforge.memory.block_reader import BlockReader
from vectorforge.memory.memory_mapper import MemoryMapper
from vectorforge.storage.metadata_store import MetadataStore
from vectorforge.storage.payload_store import PayloadStore
from vectorforge.storage.record_codec import RecordFlags
from vectorforge.storage.record_directory import DirectoryLimits, RecordDirectory
from vectorforge.storage.vector_store import VectorStore

with TemporaryDirectory() as scratch:
    opts = dict(config=EngineConfig(data_root=Path(scratch)), schema=schema, generation=1)
    vectors, texts, objects, directory = (
        cls(**opts) for cls in (VectorStore, PayloadStore, MetadataStore, RecordDirectory)
    )
    with ExitStack() as files:
        for store in (vectors, texts, objects, directory):
            files.enter_context(store.create())
        row = vectors.append(record.embedding)
        po, pl = texts.append(record.payload)
        mo, ml = objects.append(record.metadata)
        limits = DirectoryLimits(vector_rows=1, payload_size=po+pl, metadata_size=mo+ml)
        directory.append(RecordLocation(
            vector_id=record.vector_id, vector_row=row, payload_offset=po, payload_length=pl,
            metadata_offset=mo, metadata_length=ml,
            flags=RecordFlags.HAS_PAYLOAD | RecordFlags.HAS_METADATA,
        ), limits=limits)

    with ExitStack() as files:
        files.enter_context(directory.open(entry_count=1, limits=limits, active_count=1))
        files.enter_context(texts.open(committed_size=limits.payload_size))
        files.enter_context(objects.open(committed_size=limits.metadata_size))
        mapper = files.enter_context(MemoryMapper(**opts).open(committed_rows=1))
        loc = directory.lookup(record.vector_id)
        assert loc is not None
        assert mapper.read_row(loc.vector_row).tolist() == record.embedding.tolist()
        assert texts.read(loc.payload_offset, loc.payload_length) == record.payload
        assert objects.read(loc.metadata_offset, loc.metadata_length) == record.metadata
        for block in BlockReader(mapper, directory).iter_blocks():
            print(block.vector_ids.tolist(), block.vectors.shape)
```

Expected output is `[10001] (1, 3)`. Each handle pins its read boundary until close or refresh. Appending and syncing files leave that boundary unchanged. Keep both reader handles open during iteration and create a new reader after refresh. See the [Phase 3 report](docs/phase_3_completion.md) for the file formats, resource lifetime and limitations.

## Verify and reproduce

Run from the checkout with the virtual environment active.

```sh
python -m pytest -q tests/test_core.py
python -m pytest -q tests/test_binary_file.py tests/test_file_header.py tests/test_record_codec.py tests/test_binary_corruption.py
python -m pytest -q tests/test_storage_integration.py
python -m pytest -q tests/test_catalog_collection_integration.py
python -m pytest -q
python -B -m benchmarks.vector_representation
python -B -m benchmarks.file_io
```

Run experiments separately from tests. The two experiments above write timestamped results under `benchmarks/results/`. See the [Float32 decision](docs/decisions/vector_representation.md) and [I/O measurements](docs/decisions/file_io.md). For the [storage benchmark](docs/storage_benchmark.md), choose a fresh output directory and run in order.

```sh
python -B -m benchmarks.storage --output benchmarks/results/my_run
python -B -m benchmarks.storage_memory benchmarks/results/my_run
python -B -m benchmarks.storage_report benchmarks/results/my_run
```

With only `.[dev]`, benchmark tests skip when their optional dependencies are missing. Use the standard repository-root command above for the full suite. Python isolated mode (`-I`) removes the checkout from import discovery and can prevent collection of the repository-local benchmark tests. See the [completion report](docs/phase_1_completion.md) for details.

## Repository guide

| Path | Contents |
|---|---|
| `vectorforge/core/` | Enumerations, logical models, exceptions, configuration and validation |
| `vectorforge/database.py` | Database ownership, collection creation and discovery |
| `vectorforge/collection.py` | Read-only collection handles, committed record retrieval and statistics |
| `vectorforge/catalog/` | Catalog and manifest validation and atomic JSON file replacement |
| `vectorforge/storage/` | Binary access, codecs, BaseStore, VectorStore, PayloadStore, MetadataStore and RecordDirectory |
| `vectorforge/memory/` | Read-only MemoryMapper and visibility-aware BlockReader |
| `tests/` | Core contracts, integration workflows and benchmark checks |
| `benchmarks/` | Representation, file I/O and storage experiments, raw results and plots |
| `docs/` | Phase review and engineering decisions |
| `pyproject.toml` | Package metadata, dependencies and test discovery |

Phase 5 includes [manifest publication](docs/manifest_publication.md) and the [internal Commit Manager](docs/commit_manager.md). Public insertion remains pending. The next planned task is P05-T03 — Bulk Writer. See the [design](DESIGN.md), [implementation plan](IMPLEMENTATION_PLAN.md) and [progress tracker](PROGRESS.md).
