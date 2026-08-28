"""Load vendored Kaggle notebooks as immutable local evaluation opponents.

The notebooks are retained byte-for-byte in ``frozen_sources/notebooks`` and
checked against their recorded SHA-256 before execution.  This adapter exists
only for offline evaluation; it is never imported by the submitted agent.
"""

import base64
import hashlib
import inspect
import json
import types
import zlib
from pathlib import Path
from typing import Any, Callable


PROJECT_ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK_ROOT = PROJECT_ROOT / "frozen_sources" / "notebooks"


def _read_notebook(filename: str, expected_hash: str) -> dict[str, Any]:
    path = NOTEBOOK_ROOT / filename
    data = path.read_bytes()
    actual_hash = hashlib.sha256(data).hexdigest()
    if actual_hash != expected_hash:
        raise RuntimeError(
            f"Frozen notebook hash mismatch for {filename}: {actual_hash}"
        )
    return json.loads(data.decode("utf-8"))


def _code_cells(notebook: dict[str, Any]) -> list[str]:
    return [
        "".join(cell.get("source", []))
        for cell in notebook.get("cells", [])
        if cell.get("cell_type") == "code"
    ]


def _module_from_source(source: str, module_name: str) -> types.ModuleType:
    module = types.ModuleType(module_name)
    module.__file__ = f"<frozen-notebook:{module_name}>"
    exec(compile(source, module.__file__, "exec"), module.__dict__)
    return module


def load_writefile_notebook(
    filename: str, expected_hash: str, module_name: str
) -> types.ModuleType:
    """Load a notebook whose selected code cell begins with ``%%writefile``."""
    cells = _code_cells(_read_notebook(filename, expected_hash))
    source = next(
        (cell for cell in cells if cell.startswith("%%writefile main.py")),
        None,
    )
    if source is None:
        raise RuntimeError(f"No main.py writefile cell in {filename}")
    source = source.split("\n", 1)[1]
    return _module_from_source(source, module_name)


def load_blob_notebook(
    filename: str, expected_hash: str, module_name: str
) -> types.ModuleType:
    """Load a notebook that stores its agent source in a Base85/zlib blob."""
    cells = _code_cells(_read_notebook(filename, expected_hash))
    if not cells:
        raise RuntimeError(f"No code cells in {filename}")
    # The notebook's post-extraction file-writing / smoke-run section must not
    # run inside an evaluator.  Its prefix defines BLOB and SOURCE only.
    prelude = cells[0].split("\nWORK =", 1)[0]
    namespace: dict[str, Any] = {"base64": base64, "zlib": zlib}
    exec(compile(prelude, f"<frozen-notebook-prelude:{module_name}>", "exec"), namespace)
    source = namespace.get("SOURCE")
    if not isinstance(source, str):
        raise RuntimeError(f"Could not extract SOURCE from {filename}")
    return _module_from_source(source, module_name)


def load_packed_source_notebook(
    filename: str,
    expected_hash: str,
    module_name: str,
    packed_variable: str,
    assignment_marker: str,
    encoding: str,
) -> types.ModuleType:
    """Load a notebook whose first cell stores a compressed complete agent.

    The notebook's extraction cell is evaluated only up to the assignment that
    would otherwise write ``main.py``.  The compressed source is then decoded
    in-memory, so notebook archive/file-writing code is never executed during
    local evaluation.
    """
    cells = _code_cells(_read_notebook(filename, expected_hash))
    source_cell = next(
        (cell for cell in cells if packed_variable in cell),
        None,
    )
    if source_cell is None:
        raise RuntimeError(f"No {packed_variable} cell in {filename}")
    prelude = source_cell.split(assignment_marker, 1)[0]
    if prelude == source_cell:
        raise RuntimeError(f"No extraction marker in {filename}")
    namespace: dict[str, Any] = {}
    exec(compile(prelude, f"<frozen-notebook-prelude:{module_name}>", "exec"), namespace)
    packed = namespace.get(packed_variable)
    if not isinstance(packed, str):
        raise RuntimeError(f"Could not extract {packed_variable} from {filename}")
    if encoding == "base85":
        encoded = base64.b85decode(packed)
    elif encoding == "base64":
        encoded = base64.b64decode(packed)
    else:
        raise ValueError(f"Unsupported frozen source encoding: {encoding}")
    return _module_from_source(zlib.decompress(encoded).decode("utf-8"), module_name)


def as_one_argument_agent(module: types.ModuleType) -> Callable[[dict[str, Any]], dict[str, list[Any]]]:
    """Adapt notebook agents with either ``agent(obs)`` or ``agent(obs, cfg)``."""
    candidate = getattr(module, "agent", None)
    if not callable(candidate):
        raise RuntimeError(f"Frozen notebook {module.__name__} has no callable agent")
    parameters = list(inspect.signature(candidate).parameters.values())
    needs_configuration = len(parameters) >= 2

    def agent(obs: dict[str, Any]) -> dict[str, list[Any]]:
        if needs_configuration:
            return candidate(obs, {})
        return candidate(obs)

    return agent
