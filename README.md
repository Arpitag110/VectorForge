# VectorForge

VectorForge is an educational project for the ACM Student Chapter IIT Roorkee. Its goal is a persistent vector search engine built from scratch in Python and NumPy.

**Phases 1 and 2 are technically complete.** You can validate schemas, records, batches and queries in memory, perform exact binary file I/O, and serialize v1 file headers and directory entries. A record can hold an embedding, original chunk text and JSON metadata. Collection-level storage, recovery, similarity scoring, search execution and indexing are future work.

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

## Verify and reproduce

Run from the checkout with the virtual environment active.

```sh
python -m pytest -q tests/test_core.py
python -m pytest -q tests/test_binary_file.py tests/test_file_header.py tests/test_record_codec.py tests/test_binary_corruption.py
python -m pytest -q
python -B -m benchmarks.vector_representation
python -B -m benchmarks.file_io
```

Run each experiment separately from tests. Each writes timestamped results under `benchmarks/results/`. See the [Float32 decision](docs/decisions/vector_representation.md) and [I/O measurements](docs/decisions/file_io.md). The I/O experiment uses temporary files and normal OS caching. For a quick check use `python -B -m benchmarks.file_io --sizes 101 --repeats 2`.

With only `.[dev]`, benchmark tests skip when their optional dependencies are missing. Use the standard repository-root command above for the full suite. Python isolated mode (`-I`) removes the checkout from import discovery and can prevent collection of the repository-local benchmark tests. See the [completion report](docs/phase_1_completion.md) for details.

## Repository guide

| Path | Contents |
|---|---|
| `vectorforge/core/` | Enumerations, logical models, exceptions, configuration and validation |
| `vectorforge/storage/` | Binary file access, fixed-size file headers and directory entry codecs |
| `tests/` | Core contracts, integration workflows and benchmark checks |
| `benchmarks/` | Representation and file I/O experiments, raw results and plots |
| `docs/` | Phase review and engineering decisions |
| `pyproject.toml` | Package metadata, dependencies and test discovery |

See the [design](DESIGN.md), [implementation plan](IMPLEMENTATION_PLAN.md) and [progress tracker](PROGRESS.md). The next planned task is P03-T01, Base Storage Interface.
