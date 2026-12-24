# VectorForge

VectorForge is an educational project for the ACM Student Chapter IIT Roorkee. Its goal is a persistent vector search engine built from scratch in Python and NumPy.

**Phase 1 is technically complete.** You can validate collection schemas, records, batches and search requests in memory. A record can hold an embedding, the original document chunk and JSON metadata. Persistence, collection management, similarity scoring, search execution and indexing are future work.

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

## Verify and reproduce

Run from the checkout with the virtual environment active.

```sh
python -m pytest -q tests/test_core.py
python -m pytest -q
python -B -m benchmarks.vector_representation
```

The last command creates a timestamped result directory under `benchmarks/results/vector_representation/`. Run it separately from tests for cleaner timings. The [measured decision](docs/decisions/vector_representation.md) explains the memory and precision trade-offs.

With only `.[dev]`, benchmark tests skip when their optional dependencies are missing. Use the standard repository-root command above for the full suite. Python isolated mode (`-I`) removes the checkout from import discovery and can prevent collection of the repository-local benchmark tests. See the [completion report](docs/phase_1_completion.md) for details.

## Repository guide

| Path | Contents |
|---|---|
| `vectorforge/core/` | Enumerations, logical models, exceptions, configuration and validation |
| `tests/` | Core contracts, integration workflows and benchmark checks |
| `benchmarks/` | Standalone representation experiment and measured artifacts |
| `docs/` | Phase review and engineering decisions |
| `pyproject.toml` | Package metadata, dependencies and test discovery |

See the [design](DESIGN.md), [implementation plan](IMPLEMENTATION_PLAN.md) and [progress tracker](PROGRESS.md). The next planned task is P02-T01, Binary File Manager.
