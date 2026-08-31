"""Strict experiment-domain identity and artifact compatibility checks."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
import json
from pathlib import Path


@dataclass(frozen=True)
class ResearchDomainKey:
    genome_schema: str
    strategy_compiler_version: str
    execution_schema: str
    executor_profile: str
    objective_version: str
    environment_version: str

    @property
    def domain_id(self) -> str:
        canonical = json.dumps(asdict(self), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def bind_artifact(
    payload: dict,
    *,
    domain: ResearchDomainKey,
    training_dataset: Path | None = None,
) -> dict:
    """Attach immutable provenance without mutating the caller's payload."""
    result = dict(payload)
    result["domain_key"] = asdict(domain)
    result["domain_id"] = domain.domain_id
    if training_dataset is not None:
        result["training_dataset"] = str(training_dataset.resolve())
        result["training_dataset_sha256"] = file_sha256(training_dataset)
    return result


def require_compatible_artifact(
    artifact: dict,
    expected: ResearchDomainKey,
    *,
    allow_execution_residual: bool = False,
) -> None:
    """Reject stale surrogates before they can rank a new experiment domain."""
    actual = artifact.get("domain_key")
    if not isinstance(actual, dict):
        raise ValueError("artifact has no domain_key")
    expected_values = asdict(expected)
    mismatches = {
        key: (actual.get(key), value)
        for key, value in expected_values.items()
        if actual.get(key) != value
    }
    if allow_execution_residual:
        mismatches.pop("execution_schema", None)
        mismatches.pop("executor_profile", None)
    if mismatches:
        raise ValueError(f"artifact domain mismatch: {mismatches}")
