"""Persistent outer control state for the Kaggriculture optimization agent.

The existing two-loop orchestrator owns the four expensive rounds *within* a
cycle.  This module owns what happens *between* cycles: one bounded LLM
request is routed to one causal layer, the resulting cycle is audited, and
only then may another request be made.  It is intentionally independent of
the competition entry point and stores only JSON-serialisable control data.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any


LOOP_SCHEMA = "kaggriculture_optimization_agent_loop_v1"
LAYERS = ("macro", "phase", "execution", "search_space")
STAGES = (
    "select_change", "build_cycle", "run_cycle", "audit_cycle",
    "review_cycle", "paused", "stopped",
)


@dataclass(frozen=True)
class ExperimentRoute:
    """One causally clean experiment family selected by a change request."""

    change_layer: str
    experiment_family: str
    fixed_layers: tuple[str, ...]


def route_change(change: dict[str, Any]) -> ExperimentRoute:
    """Map one validated LLM request to its only permitted experiment family.

    ``search_space`` expands a *future* search family; it never changes a
    policy by itself.  A phase-control expansion is therefore a phase-only
    experiment, whereas the remaining supported groups are macro-only.
    """
    layer = str(change.get("change_layer", ""))
    if layer == "macro":
        return ExperimentRoute(layer, "macro_control", ("phase", "execution"))
    if layer == "phase":
        return ExperimentRoute(layer, "phase_control", ("macro", "execution"))
    if layer == "execution":
        return ExperimentRoute(layer, "execution_matched", ("macro", "phase"))
    if layer == "search_space":
        groups = set(change.get("search_space", {}).get("gene_groups", ()))
        family = "phase_control" if groups == {"phase_control"} else "macro_control"
        fixed = ("macro", "execution") if family == "phase_control" else ("phase", "execution")
        return ExperimentRoute(layer, family, fixed)
    raise ValueError("cannot route an unknown change layer")


def _now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def _write_json(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, ensure_ascii=False), encoding="utf-8")
    temporary.replace(path)


@dataclass
class OptimizationLoopState:
    """The durable source of truth for a resumable outer optimization loop."""

    loop_id: str
    output_dir: str
    stage: str = "select_change"
    iteration: int = 0
    pending_change: dict[str, Any] | None = None
    current_cycle: dict[str, Any] | None = None
    completed_cycles: list[dict[str, Any]] = field(default_factory=list)
    best_real_evidence: dict[str, Any] | None = None
    stop_reason: str | None = None
    events: list[dict[str, Any]] = field(default_factory=list)
    updated_at: str = field(default_factory=_now)

    def __post_init__(self) -> None:
        if not self.loop_id.strip() or not self.output_dir.strip():
            raise ValueError("loop_id and output_dir cannot be empty")
        if self.stage not in STAGES:
            raise ValueError(f"unknown loop stage: {self.stage}")
        if self.iteration < 0:
            raise ValueError("iteration cannot be negative")

    def event(self, name: str, **details: Any) -> None:
        self.events.append({"at": _now(), "event": name, **details})
        self.updated_at = _now()

    def set_pending_change(self, change: dict[str, Any]) -> None:
        """Accept exactly one already-validated causal-layer request."""
        layer = str(change.get("change_layer", ""))
        if layer not in LAYERS:
            raise ValueError("pending change must select exactly one known layer")
        if layer == "search_space":
            if not isinstance(change.get("search_space"), dict):
                raise ValueError("search-space change requires search_space details")
        elif not isinstance(change.get("candidate_genome"), dict):
            raise ValueError(f"{layer} change requires a validated candidate_genome")
        self.pending_change = change
        self.stage = "build_cycle"
        self.event("change_accepted", change_layer=layer)

    def register_cycle(self, cycle: dict[str, Any]) -> None:
        if self.stage != "build_cycle":
            raise ValueError("a cycle can only be registered from build_cycle")
        required = ("cycle_id", "manifest_path", "state_path", "output_dir", "change_layer")
        missing = [key for key in required if not str(cycle.get(key, "")).strip()]
        if missing:
            raise ValueError("cycle record missing: " + ", ".join(missing))
        if cycle["change_layer"] != self.pending_change["change_layer"]:
            raise ValueError("cycle layer does not match pending change")
        self.current_cycle = cycle
        self.stage = "run_cycle"
        self.event("cycle_built", cycle_id=cycle["cycle_id"], change_layer=cycle["change_layer"])

    def register_cycle_result(self, result: dict[str, Any]) -> None:
        if self.stage != "run_cycle" or self.current_cycle is None:
            raise ValueError("cycle result requires an active run_cycle")
        status = str(result.get("status", ""))
        if status not in {"completed", "paused", "stopped", "failed"}:
            raise ValueError("cycle result has unknown status")
        self.current_cycle["result"] = result
        if status == "completed":
            self.stage = "audit_cycle"
        else:
            self.stage = "paused" if status in {"paused", "failed"} else "stopped"
            self.stop_reason = str(result.get("stop_reason") or f"cycle_{status}")
        self.event("cycle_finished", status=status)

    def audit_cycle(
        self,
        evidence: dict[str, Any],
        *,
        peak_stop_score: float = 150_000.0,
        stable_stop_score: float = 120_000.0,
        stable_minimum_seeds: int = 40,
    ) -> None:
        if self.stage != "audit_cycle" or self.current_cycle is None:
            raise ValueError("audit requires a completed active cycle")
        if int(evidence.get("agent_error_turns", -1)) != 0:
            self.stage, self.stop_reason = "paused", "agent_error_turns_detected"
            self.event("audit_failed", reason=self.stop_reason)
            return
        if not bool(evidence.get("complete", False)):
            self.stage, self.stop_reason = "paused", "incomplete_real_rollouts"
            self.event("audit_failed", reason=self.stop_reason)
            return
        score = float(evidence.get("max_real_score", 0.0))
        self.current_cycle["evidence"] = evidence
        previous_best = float((self.best_real_evidence or {}).get("max_real_score", float("-inf")))
        if score >= previous_best:
            self.best_real_evidence = evidence
        if score >= peak_stop_score:
            self.stage, self.stop_reason = "stopped", "real_zero_error_peak_score_at_least_150000"
            self.event("stop_gate_triggered", score=score)
            return
        heldout = evidence.get("heldout", {})
        if (
            isinstance(heldout, dict)
            and bool(heldout.get("complete", False))
            and int(heldout.get("agent_error_turns", -1)) == 0
            and int(heldout.get("seed_count", 0)) >= stable_minimum_seeds
            and float(heldout.get("mean_score", float("-inf"))) >= stable_stop_score
        ):
            self.stage, self.stop_reason = "stopped", "stable_heldout_mean_score_at_least_120000"
            self.event(
                "stable_stop_gate_triggered",
                mean_score=float(heldout["mean_score"]),
                seed_count=int(heldout["seed_count"]),
            )
            return
        self.stage = "review_cycle"
        self.event("audit_passed", max_real_score=score)

    def complete_review(self, review: dict[str, Any]) -> None:
        if self.stage != "review_cycle" or self.current_cycle is None:
            raise ValueError("review requires an audited active cycle")
        if not isinstance(review.get("change_request"), dict):
            raise ValueError("review must contain a bounded next change_request")
        self.current_cycle["review"] = review
        self.completed_cycles.append(self.current_cycle)
        self.current_cycle = None
        self.pending_change = review["change_request"]
        self.iteration += 1
        self.stage = "build_cycle"
        self.event("review_accepted_next_change", change_layer=self.pending_change.get("change_layer"))

    def to_dict(self) -> dict[str, Any]:
        value = asdict(self)
        value["schema"] = LOOP_SCHEMA
        return value

    def checkpoint(self, path: Path) -> None:
        self.updated_at = _now()
        _write_json(path, self.to_dict())

    @classmethod
    def load(cls, path: Path) -> "OptimizationLoopState":
        value = json.loads(path.read_text(encoding="utf-8"))
        if value.get("schema") != LOOP_SCHEMA:
            raise ValueError("optimization loop state schema mismatch")
        value.pop("schema", None)
        return cls(**value)
