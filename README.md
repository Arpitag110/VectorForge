# VectorForge

VectorForge is an educational project for the ACM Student Chapter IIT Roorkee.
The goal is to build a persistent vector search engine from scratch with Python
and NumPy. This first increment provides package setup and canonical string
enums. Storage, similarity computation and search are planned.

## Development setup

Use Python 3.12 or newer. From the repository root, create a virtual environment
if you do not already have one. The editable install includes NumPy and the
`dev` extra adds pytest.

### Windows PowerShell

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m pytest -q
```

### Linux and macOS

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -e ".[dev]"
.venv/bin/python -m pytest -q
```

## Core enumerations

Import `DistanceMetric`, `DataType`, `IndexType` and `StorageType` from
`vectorforge.core.enums`. Values are case-sensitive. For example,
`DistanceMetric("dot_product")` resolves to `DistanceMetric.DOT_PRODUCT`.
A recognized identifier alone does not establish backend availability.

See the [design](DESIGN.md), [implementation plan](IMPLEMENTATION_PLAN.md)
and [progress tracker](PROGRESS.md) for scope and verification evidence.
