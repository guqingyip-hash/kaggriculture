"""Canonical, append-safe research data contracts.

The optimization loop deliberately writes immutable per-round JSONL evidence.
This module provides a *derived* cross-cycle view without rewriting that raw
evidence.  It keeps macro, phase and execution experiments separable through
an explicit domain key while preserving enough provenance for later surrogate,
long-horizon and lineage analyses.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
import json
from pathlib import Path
from typing import Any, Iterable


CANONICAL_EPISODE_SCHEMA = "kaggriculture_canonical_episode_v1"
DAILY_TRAJECTORY_SCHEMA = "kaggriculture_daily_trajectory_v1"
DATASET_MANIFEST_SCHEMA = "kaggriculture_research_dataset_manifest_v1"


@dataclass(frozen=True)
class DailyTrajectory:
    """A factual start-of-day snapshot for delayed-return modelling.

    ``future_*`` fields are intentionally optional.  A collector records the
    state first; the dataset builder can attach realised future labels only
    after the episode ends.  This avoids leaking terminal information into a
    decision-time feature vector.

    ``features`` is an optional escape hatch for collectors that snapshot a
    generic decision-time feature vector (for example the joint V4 rollout's
    ``observation_features`` output) that does not map cleanly onto the named
    scalar slots above.  Carrying the raw features alongside the normalised
    slots keeps trajectory evidence lossless for later sequence/ablation
    models without forcing every collector into an invented slot mapping.
    """

    episode_uid: str
    day: int
    money: float
    land_tiles: int | None = None
    hand_count: int | None = None
    crop_units: int | None = None
    livestock_units: int | None = None
    shed_units: int | None = None
    stage_name: str | None = None
    executor_id: str | None = None
    task_queue_size: int | None = None
    assigned_tasks: int | None = None
    avoidable_pass_hours: int | None = None
    future_score_day_1: float | None = None
    future_score_day_3: float | None = None
    future_score_day_7: float | None = None
    future_score_day_15: float | None = None
    terminal_score: float | None = None
    features: dict[str, Any] | None = None

    def to_record(self) -> dict[str, Any]:
        record = asdict(self)
        record["trajectory_schema"] = DAILY_TRAJECTORY_SCHEMA
        return record


def _require(row: dict[str, Any], key: str) -> Any:
    if key not in row:
        raise ValueError(f"rollout label lacks required field: {key}")
    return row[key]


def _json_fingerprint(value: Any) -> str:
    payload = json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def canonical_episode(
    row: dict[str, Any],
    *,
    cycle_id: str,
    label_path: Path,
    manifest_hash: str | None = None,
    code_version: str | None = None,
) -> dict[str, Any]:
    """Normalize one immutable rollout label into a cross-cycle record.

    The source path and cycle id are part of the UID: older collectors reused
    simple episode ids such as ``v2_g17__pass__s42__seat0`` in later cycles.
    Treating that string alone as globally unique would silently discard valid
    historical evidence.
    """

    # The original unified V2 collector predates an explicit ``label_schema``
    # field.  Its policy schema and required episode fields are sufficient to
    # identify it, so normalize it explicitly instead of rejecting valuable
    # historical evidence or pretending it already has the newer field.
    label_schema = str(row.get("label_schema", ""))
    if not label_schema and row.get("policy_schema_version") == "unified_v2":
        label_schema = "unified_v2_rollout_v1"
    if not label_schema:
        raise ValueError("rollout label lacks label_schema and recognizable policy schema")
    # The joint V4 collector carries an explicit ``domain_key`` and separate
    # ``macro_genome``/``execution_genome`` objects instead of a single legacy
    # ``policy_schema_version`` + ``genome`` pair.  Treat its presence as the
    # provenance the older labels expressed through a policy schema.
    if label_schema == "joint_v4_rollout_v1":
        if not isinstance(row.get("domain_key"), dict):
            raise ValueError("joint_v4 rollout label must carry an explicit domain_key")
    elif label_schema not in {"execution_matched_rollout_v1"} and "policy_schema_version" not in row:
        raise ValueError("unsupported rollout label: policy schema is missing")
    episode_id = str(_require(row, "episode_id"))
    final_score = float(_require(row, "final_score"))
    errors = int(row.get("agent_error_turns", 0))
    # Joint V4 candidates are a product of two independently versioned genomes,
    # so there is no single ``genome`` object to hash as the policy identity.
    # Treat the macro genome as the primary genome and keep the execution
    # genome on its own slot, mirroring the label layout.
    genome = row.get("genome")
    if genome is None and label_schema == "joint_v4_rollout_v1":
        genome = row.get("macro_genome")
    if not isinstance(genome, dict):
        raise ValueError("rollout label genome must be an object")
    executor_id = str(row.get("executor_id", row.get("executor_profile", genome.get("executor_profile", "unknown"))))
    if label_schema == "joint_v4_rollout_v1":
        # A joint Macro x Execution candidate is neither a pure execution
        # sweep under a fixed macro panel nor a macro-phase study.  Keep it in
        # its own family so aggregate manifest counts cannot silently mix it
        # into either existing evidence class.
        experiment_family = "joint_v4"
    else:
        experiment_family = (
            "execution"
            if label_schema in {"execution_matched_rollout_v1", "execution_v3_rollout_v1"}
            else "macro_phase"
        )
    explicit_domain = row.get("domain_key")
    if explicit_domain is not None:
        domain_key = json.dumps(explicit_domain, sort_keys=True, default=str)
        domain_key_source = "collector"
    else:
        # Old macro labels did not persist a domain key.  Their policy schema,
        # compiler and executor still define the minimum safe reuse domain.
        # Mark this as inferred so later callers can require newer explicit
        # provenance for stricter studies.
        domain_key = json.dumps({
            "policy_schema_version": row.get("policy_schema_version"),
            "strategy_compiler_version": row.get("strategy_compiler_version"),
            "executor_id": executor_id,
            "executor_version": row.get("executor_version"),
            "objective": "own_score_and_margin",
        }, sort_keys=True, default=str)
        domain_key_source = "inferred_from_label"
    fingerprint = _json_fingerprint({
        "cycle_id": cycle_id,
        "label_path": str(label_path),
        "episode_id": episode_id,
    })
    return {
        "canonical_schema": CANONICAL_EPISODE_SCHEMA,
        "episode_uid": f"ep_{fingerprint}",
        "cycle_id": cycle_id,
        "source_label_path": str(label_path),
        "source_label_schema": label_schema,
        "experiment_family": experiment_family,
        "domain_key": domain_key,
        "domain_key_source": domain_key_source,
        "manifest_hash": manifest_hash,
        "code_version": code_version,
        "episode_id": episode_id,
        "policy_schema_version": row.get("policy_schema_version"),
        "strategy_compiler_version": row.get("strategy_compiler_version"),
        "executor_id": executor_id,
        "executor_version": row.get("executor_version"),
        "genome_id": row.get("genome_id", row.get("policy_id")),
        "genome": genome,
        "genome_hash": _json_fingerprint(genome),
        "execution_genome": row.get("execution_genome"),
        "execution_genome_hash": (
            _json_fingerprint(row["execution_genome"])
            if isinstance(row.get("execution_genome"), dict) else None
        ),
        "parent_genome_ids": list(row.get("parent_genome_ids", ())),
        "island_id": row.get("island_id"),
        "source_arm": row.get("source_arm"),
        "generation": row.get("generation"),
        "opponent": row.get("opponent", row.get("environment_opponent", "unknown")),
        "seed": row.get("seed"),
        "seat": row.get("seat"),
        "final_score": final_score,
        "opponent_score": row.get("opponent_score"),
        "score_difference": row.get("score_difference"),
        "outcome": row.get("outcome"),
        "agent_error_turns": errors,
        # Joint V4 rollouts snapshot a per-day decision-time trajectory with
        # delayed-return labels.  Preserve it verbatim on the canonical record
        # so a later long-horizon/sequence consumer can normalise it without
        # re-reading the raw label file.  Other collectors emit no trajectory.
        "trajectory": row.get("trajectory"),
        "trajectory_schema": (
            DAILY_TRAJECTORY_SCHEMA if isinstance(row.get("trajectory"), list) else None
        ),
        "partitions": {
            key: row.get(key)
            for key in (
                "genome_partition", "seed_partition", "opponent_partition",
                "town_partition", "strict_partition",
            )
            if key in row
        },
    }


def canonical_episode_to_trajectory(
    episode: dict[str, Any],
) -> list[dict[str, Any]]:
    """Normalise a canonical episode's raw per-day rows into trajectory records.

    The joint V4 collector snapshots one ``observation_features`` vector per
    day together with delayed-return labels.  This builds one
    ``DailyTrajectory`` record per snapshot day.

    Named scalar slots are derived only where the generic feature vector
    supports an exact reading; anything that would require inventing semantics
    stays ``None`` and the full raw vector is preserved on ``features`` for
    downstream sequence/ablation models.

    ``future_score_day_N`` carries the observed cash at day + N (the raw
    ``t_plus_N_future_money`` value).  A missing horizon (episode too short, or
    a day label that never fired) yields ``None`` rather than a fabricated
    zero, so short episodes cannot masquerade as zero-return training targets.
    """

    raw_rows = episode.get("trajectory")
    if not isinstance(raw_rows, list):
        return []
    episode_uid = str(_require(episode, "episode_uid"))
    horizon_slots = {1: "future_score_day_1", 3: "future_score_day_3",
                     7: "future_score_day_7", 15: "future_score_day_15"}
    records: list[dict[str, Any]] = []
    for raw in raw_rows:
        if not isinstance(raw, dict):
            continue
        features = raw.get("features")
        features = features if isinstance(features, dict) else None
        day = int(raw["day"])
        money = float(raw["money"])
        own = (features or {}).get("own", {}) if features else {}
        own = own if isinstance(own, dict) else {}
        tile_counts = own.get("tile_counts", {})
        tile_counts = tile_counts if isinstance(tile_counts, dict) else {}
        crop_units = sum(
            int(value)
            for key, value in tile_counts.items()
            if str(key).startswith("CROP_")
        ) or None
        livestock_units = sum(
            int(value)
            for key, value in tile_counts.items()
            if str(key).startswith("ANIMAL_")
        ) or None
        row: dict[str, Any] = {
            "trajectory_schema": DAILY_TRAJECTORY_SCHEMA,
            "episode_uid": episode_uid,
            "day": day,
            "money": money,
            "land_tiles": None,
            "hand_count": own.get("hands"),
            "crop_units": crop_units,
            "livestock_units": livestock_units,
            "shed_units": None,
            "stage_name": None,
            "executor_id": None,
            "features": features,
        }
        terminal_score = raw.get("terminal_score")
        row["terminal_score"] = None if terminal_score is None else float(terminal_score)
        for horizon, slot in horizon_slots.items():
            future_money = raw.get(f"t_plus_{horizon}_future_money")
            row[slot] = None if future_money is None else float(future_money)
        records.append(validate_trajectory(row))
    return records


def validate_trajectory(row: dict[str, Any]) -> dict[str, Any]:
    """Reject malformed future-learning rows before they reach a model.

    ``features`` is an optional generic vector, so extra keys are tolerated
    rather than rejected; the scalar slots that a consumer may rely on are
    still required.  A row is invalid only when it is missing a core field,
    names an unknown trajectory schema, or has a negative day.
    """

    if row.get("trajectory_schema") != DAILY_TRAJECTORY_SCHEMA:
        raise ValueError("unknown trajectory schema")
    core = {
        "episode_uid", "day", "money", "trajectory_schema",
    }
    missing = core - set(row)
    if missing:
        raise ValueError(f"trajectory schema missing core fields: {sorted(missing)}")
    if int(row["day"]) < 0:
        raise ValueError("trajectory day must be non-negative")
    return row


def build_dataset_manifest(
    episodes: Iterable[dict[str, Any]], *, source_root: Path,
) -> dict[str, Any]:
    """Summarise data domains so incompatible evidence cannot be mixed silently."""

    rows = list(episodes)
    domains: dict[str, int] = {}
    families: dict[str, int] = {}
    cycles: set[str] = set()
    errors = 0
    for row in rows:
        domains[str(row["domain_key"])] = domains.get(str(row["domain_key"]), 0) + 1
        families[str(row["experiment_family"])] = families.get(str(row["experiment_family"]), 0) + 1
        cycles.add(str(row["cycle_id"]))
        errors += int(row["agent_error_turns"])
    return {
        "dataset_manifest_schema": DATASET_MANIFEST_SCHEMA,
        "source_root": str(source_root),
        "episode_count": len(rows),
        "cycle_count": len(cycles),
        "cycle_ids": sorted(cycles),
        "domain_counts": dict(sorted(domains.items())),
        "experiment_family_counts": dict(sorted(families.items())),
        "agent_error_turns": errors,
        "reuse_rules": {
            "macro_surrogate": "train only within a compatible policy schema, compiler version and domain key",
            "execution_surrogate": "train only within a fixed macro panel and matching execution domain",
            "neural_long_horizon": "requires daily trajectory rows with decision-time features and delayed labels",
        },
    }
