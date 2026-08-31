"""Resumable controller for the two-layer, two-round research cycle.

This module is the control plane only.  It does not silently mutate the
competition entry point and it does not pretend that a surrogate is a real
rollout.  Concrete macro/execution searchers are injected as round runners so
that their data contracts can be tested independently.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any, Callable, Iterable, Protocol


MANIFEST_SCHEMA = "two_loop_cycle_manifest_v1"
STATE_SCHEMA = "two_loop_cycle_state_v1"
ROUND_ORDER = ("macro_r1", "macro_r2", "execution_r1", "execution_r2")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass(frozen=True)
class CycleBudget:
    """Hard limits for one outer cycle."""

    macro_r1_candidates: int = 100
    macro_r2_candidates: int = 30
    execution_r1_candidates: int = 40
    execution_r2_candidates: int = 20
    max_outer_cycles: int = 1

    def validate(self) -> None:
        values = asdict(self)
        if any(int(value) <= 0 for value in values.values()):
            raise ValueError("cycle budgets must all be positive")


@dataclass(frozen=True)
class CycleManifest:
    """Immutable description of the domain and budgets for one cycle."""

    cycle_id: str
    outer_iteration: int
    output_dir: str
    macro_schema_version: str = "staged_capacity_v5"
    execution_schema_version: str = "execution_v2"
    environment_version: str = "kaggriculture-local"
    fixed_executor_id: str = "E2_transport_chain"
    opponents: tuple[str, ...] = ()
    seeds: tuple[int, ...] = ()
    seats: tuple[int, ...] = (0,)
    objective: str = "maximize own terminal score with no Agent errors"
    budget: CycleBudget = field(default_factory=CycleBudget)
    parent_cycle_id: str | None = None
    source_memory_ids: tuple[str, ...] = ()
    parameters: dict[str, Any] = field(default_factory=dict)
    created_at: str = field(default_factory=_now)

    def __post_init__(self) -> None:
        if not self.cycle_id.strip():
            raise ValueError("cycle_id cannot be empty")
        if self.outer_iteration < 0:
            raise ValueError("outer_iteration cannot be negative")
        if not self.output_dir.strip():
            raise ValueError("output_dir cannot be empty")
        if not self.seeds:
            raise ValueError("at least one seed is required")
        if not self.seats:
            raise ValueError("at least one seat is required")
        if any(int(seat) < 0 for seat in self.seats):
            raise ValueError("seat ids must be non-negative")
        self.budget.validate()

    def to_dict(self) -> dict[str, Any]:
        value = asdict(self)
        value["schema"] = MANIFEST_SCHEMA
        value["opponents"] = list(self.opponents)
        value["seeds"] = list(self.seeds)
        value["seats"] = list(self.seats)
        value["source_memory_ids"] = list(self.source_memory_ids)
        return value

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "CycleManifest":
        if value.get("schema") != MANIFEST_SCHEMA:
            raise ValueError("cycle manifest schema mismatch")
        raw_budget = value.get("budget", {})
        return cls(
            cycle_id=str(value["cycle_id"]),
            outer_iteration=int(value["outer_iteration"]),
            output_dir=str(value["output_dir"]),
            macro_schema_version=str(value.get("macro_schema_version", "staged_capacity_v5")),
            execution_schema_version=str(value.get("execution_schema_version", "execution_v2")),
            environment_version=str(value.get("environment_version", "kaggriculture-local")),
            fixed_executor_id=str(value.get("fixed_executor_id", "E2_transport_chain")),
            opponents=tuple(str(item) for item in value.get("opponents", [])),
            seeds=tuple(int(item) for item in value.get("seeds", [])),
            seats=tuple(int(item) for item in value.get("seats", [0])),
            objective=str(value.get("objective", "maximize own terminal score with no Agent errors")),
            budget=CycleBudget(**{key: int(item) for key, item in raw_budget.items()}),
            parent_cycle_id=value.get("parent_cycle_id"),
            source_memory_ids=tuple(str(item) for item in value.get("source_memory_ids", [])),
            parameters=dict(value.get("parameters", {})),
            created_at=str(value.get("created_at", _now())),
        )

    def write(self, path: Path) -> None:
        _write_json(path, self.to_dict())


@dataclass(frozen=True)
class RoundResult:
    """A completed (or failed) round artifact returned by a concrete runner."""

    round_name: str
    status: str
    report_path: str | None = None
    candidate_count: int = 0
    episode_count: int = 0
    agent_error_turns: int = 0
    metadata: dict[str, Any] = field(default_factory=dict)
    message: str = ""

    def __post_init__(self) -> None:
        if self.round_name not in ROUND_ORDER:
            raise ValueError(f"unknown round: {self.round_name}")
        if self.status not in {"completed", "failed", "paused"}:
            raise ValueError("round status must be completed, failed, or paused")
        if min(self.candidate_count, self.episode_count, self.agent_error_turns) < 0:
            raise ValueError("round counts cannot be negative")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ReviewDecision:
    """Structured decision made after all four rounds."""

    decision: str
    primary_bottleneck: str
    next_high_level_hypothesis: str
    required_controls: tuple[str, ...] = ()
    evidence_summary: tuple[str, ...] = ()
    next_source_questions: tuple[str, ...] = ()
    reason: str = ""

    def __post_init__(self) -> None:
        if self.decision not in {"continue", "pause", "stop"}:
            raise ValueError("review decision must be continue, pause, or stop")
        if self.primary_bottleneck not in {"macro", "execution", "interaction", "insufficient_evidence", "none"}:
            raise ValueError("unknown primary bottleneck")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class CycleState:
    """Mutable checkpoint; this is the only control-plane state we rewrite."""

    cycle_id: str
    outer_iteration: int
    status: str = "pending"
    phase: str = "not_started"
    completed_rounds: list[str] = field(default_factory=list)
    artifacts: dict[str, str] = field(default_factory=dict)
    round_results: dict[str, dict[str, Any]] = field(default_factory=dict)
    review: dict[str, Any] | None = None
    stop_reason: str | None = None
    events: list[dict[str, Any]] = field(default_factory=list)
    updated_at: str = field(default_factory=_now)

    def event(self, name: str, **details: Any) -> None:
        self.events.append({"at": _now(), "event": name, **details})
        self.updated_at = _now()

    def checkpoint(self, path: Path) -> None:
        self.updated_at = _now()
        _write_json(path, self.to_dict())

    def to_dict(self) -> dict[str, Any]:
        value = asdict(self)
        value["schema"] = STATE_SCHEMA
        return value

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "CycleState":
        if value.get("schema") != STATE_SCHEMA:
            raise ValueError("cycle state schema mismatch")
        return cls(
            cycle_id=str(value["cycle_id"]),
            outer_iteration=int(value["outer_iteration"]),
            status=str(value.get("status", "pending")),
            phase=str(value.get("phase", "not_started")),
            completed_rounds=[str(item) for item in value.get("completed_rounds", [])],
            artifacts={str(key): str(item) for key, item in value.get("artifacts", {}).items()},
            round_results=dict(value.get("round_results", {})),
            review=value.get("review"),
            stop_reason=value.get("stop_reason"),
            events=list(value.get("events", [])),
            updated_at=str(value.get("updated_at", _now())),
        )

    @classmethod
    def load(cls, path: Path) -> "CycleState":
        return cls.from_dict(json.loads(path.read_text(encoding="utf-8")))


class RoundRunner(Protocol):
    def __call__(self, round_name: str, manifest: CycleManifest, state: CycleState) -> RoundResult: ...


class StopGate(Protocol):
    def __call__(self, manifest: CycleManifest, state: CycleState) -> tuple[bool, str]: ...


class ReviewRunner(Protocol):
    def __call__(
        self, manifest: CycleManifest, state: CycleState, results: tuple[RoundResult, ...]
    ) -> ReviewDecision: ...


class JsonLanguageModel(Protocol):
    def complete_json(self, *, system: str, task: str, payload: dict[str, Any]) -> dict[str, Any]: ...


class LLMReviewAgent:
    """Turn four structured round reports into a bounded review decision."""

    def __init__(self, model: JsonLanguageModel) -> None:
        self.model = model

    def __call__(
        self, manifest: CycleManifest, state: CycleState, results: tuple[RoundResult, ...]
    ) -> ReviewDecision:
        response = self.model.complete_json(
            system=(
                "You are ReviewAgent for a two-layer evolutionary optimization experiment. "
                "Use only the supplied reports. Return exactly one JSON object with a review object. "
                "The decision must be continue, pause, or stop. Never promote a strategy from surrogate "
                "predictions alone. Identify whether the bottleneck is macro, execution, interaction, "
                "or insufficient_evidence, and require matched held-out controls."
            ),
            task="Audit Macro R1/R2 and Execution R1/R2, then choose the next bounded experiment.",
            payload={
                "manifest": manifest.to_dict(),
                "state": state.to_dict(),
                "round_results": [result.to_dict() for result in results],
            },
        )
        value = response.get("review", response)
        if not isinstance(value, dict):
            raise ValueError("ReviewAgent returned no review object")
        required = ("decision", "primary_bottleneck", "next_high_level_hypothesis")
        missing = [key for key in required if not str(value.get(key, "")).strip()]
        if missing:
            raise ValueError(f"ReviewAgent review missing fields: {', '.join(missing)}")
        return ReviewDecision(
            decision=str(value["decision"]),
            primary_bottleneck=str(value["primary_bottleneck"]),
            next_high_level_hypothesis=str(value["next_high_level_hypothesis"]),
            required_controls=tuple(str(item) for item in value.get("required_controls", [])),
            evidence_summary=tuple(str(item) for item in value.get("evidence_summary", [])),
            next_source_questions=tuple(str(item) for item in value.get("next_source_questions", [])),
            reason=str(value.get("reason", "")),
        )


def _write_json(path: Path, value: dict[str, Any]) -> None:
    """Write a checkpoint atomically enough for an interrupted local run."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, ensure_ascii=False), encoding="utf-8")
    temporary.replace(path)


def default_stop_gate(manifest: CycleManifest, state: CycleState) -> tuple[bool, str]:
    """Deterministic safety gate used when no external stop gate is supplied.

    The 120k threshold is a discovery alert, not a promotion decision.  The
    round runner records ``max_score`` from real labels, so this gate can stop
    before the next round without trusting a surrogate prediction.
    """
    for result in state.round_results.values():
        if int(result.get("agent_error_turns", 0)):
            return True, "agent_error_turns_detected"
        if float(result.get("metadata", {}).get("max_score", 0.0)) >= 120_000.0:
            return True, "candidate_discovery_score_at_least_120000"
    return False, ""


def default_review(
    manifest: CycleManifest, state: CycleState, results: tuple[RoundResult, ...]
) -> ReviewDecision:
    """Conservative non-LLM review, useful for offline and test runs."""
    errors = sum(result.agent_error_turns for result in results)
    if errors:
        return ReviewDecision(
            decision="pause", primary_bottleneck="execution",
            next_high_level_hypothesis="repair the executor contract before searching policy genes",
            required_controls=("zero Agent errors",),
            reason="deterministic review found Agent errors",
        )
    return ReviewDecision(
        decision="continue", primary_bottleneck="insufficient_evidence",
        next_high_level_hypothesis="collect more matched held-out labels before promotion",
        required_controls=("same seed/opponent/seat panel", "zero Agent errors"),
        reason="default review never promotes from a surrogate-only result",
    )


class TwoLoopResearchOrchestrator:
    """Run Macro R1/R2 then Execution R1/R2 with resumable checkpoints."""

    def __init__(
        self,
        *,
        runner: RoundRunner,
        review: ReviewRunner | None = None,
        stop_gate: StopGate | None = None,
    ) -> None:
        self.runner = runner
        self.review = review or default_review
        self.stop_gate = stop_gate or default_stop_gate

    def run_cycle(
        self,
        manifest: CycleManifest,
        *,
        state: CycleState | None = None,
        state_path: Path | None = None,
    ) -> CycleState:
        """Run one cycle, skipping already completed rounds on resume."""
        state = state or CycleState(manifest.cycle_id, manifest.outer_iteration)
        if state.cycle_id != manifest.cycle_id:
            raise ValueError("state and manifest cycle ids differ")
        if state.outer_iteration != manifest.outer_iteration:
            raise ValueError("state and manifest outer iterations differ")
        checkpoint = state_path or Path(manifest.output_dir) / "cycle_state.json"
        manifest.write(Path(manifest.output_dir) / "cycle_manifest.json")
        state.event("cycle_started", resumed=bool(state.completed_rounds))
        state.status = "running"
        state.stop_reason = None
        state.checkpoint(checkpoint)

        for round_name in ROUND_ORDER:
            if round_name in state.completed_rounds:
                continue
            stopped, reason = self.stop_gate(manifest, state)
            if stopped:
                state.status, state.stop_reason = "stopped", reason
                state.event("stop_gate_triggered", reason=reason, phase=round_name)
                state.checkpoint(checkpoint)
                return state
            state.phase = round_name
            state.event("round_started", round_name=round_name)
            state.checkpoint(checkpoint)
            try:
                result = self.runner(round_name, manifest, state)
            except Exception as exc:  # checkpoint failure as a first-class outcome
                state.status, state.stop_reason = "paused", f"runner_exception:{type(exc).__name__}"
                state.event("round_exception", round_name=round_name, message=str(exc))
                state.checkpoint(checkpoint)
                return state
            state.round_results[round_name] = result.to_dict()
            if result.report_path:
                state.artifacts[round_name] = result.report_path
            if result.status != "completed":
                state.status, state.stop_reason = result.status, result.message or f"round_{result.status}"
                state.event("round_not_completed", round_name=round_name, status=result.status)
                state.checkpoint(checkpoint)
                return state
            state.completed_rounds.append(round_name)
            state.event("round_completed", round_name=round_name, episodes=result.episode_count)
            state.checkpoint(checkpoint)

        results = tuple(RoundResult(**state.round_results[name]) for name in ROUND_ORDER)
        decision = self.review(manifest, state, results)
        state.review = decision.to_dict()
        state.phase = "review"
        state.event("review_completed", decision=decision.decision, bottleneck=decision.primary_bottleneck)
        if decision.decision == "continue":
            state.status = "completed"
        else:
            state.status = decision.decision
            state.stop_reason = decision.reason or f"review_{decision.decision}"
        state.checkpoint(checkpoint)
        return state

    def run_until_stop(
        self,
        manifests: Iterable[CycleManifest],
        *,
        state_dir: Path | None = None,
    ) -> list[CycleState]:
        """Run supplied outer cycles, stopping at the first non-continue review."""
        outcomes: list[CycleState] = []
        for manifest in manifests:
            state_path = (state_dir / f"{manifest.cycle_id}.json") if state_dir else None
            state = CycleState.load(state_path) if state_path and state_path.exists() else None
            result = self.run_cycle(manifest, state=state, state_path=state_path)
            outcomes.append(result)
            if result.status != "completed":
                break
        return outcomes
