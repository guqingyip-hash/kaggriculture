"""Deterministic evidence judges for evidence-gated research topics.

Language models may formulate questions and mechanisms, but verdicts over a
known Kaggriculture report schema are computed locally and reproducibly.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


@dataclass(frozen=True)
class EvidenceVerdict:
    topic_id: str
    status: str
    summary: str
    measurements: dict[str, float]


def judge_evidence_report(*, topic_id: str, report: dict[str, Any]) -> EvidenceVerdict:
    """Return a topic-specific, deterministic verdict for one report."""
    if topic_id == "execution_e7_pass_root_cause":
        return _judge_e7_pass_root_cause(report)
    raise ValueError(f"no deterministic evidence judge registered for {topic_id}")


def _judge_e7_pass_root_cause(report: dict[str, Any]) -> EvidenceVerdict:
    if report.get("schema") != "e7_late_pass_root_cause_v1":
        raise ValueError("E7 root-cause topic requires e7_late_pass_root_cause_v1")
    records = list(report.get("records", []))
    if not records or any(int(row.get("agent_error_turns", 0)) for row in records):
        return EvidenceVerdict(
            "execution_e7_pass_root_cause", "inconclusive",
            "Root-cause report is empty or contains focal-agent errors.", {},
        )
    aggregate = report.get("aggregate_root_causes", {})
    e2 = aggregate.get("E2_transport_chain", {})
    e7 = aggregate.get("E7_guarded_late_chain", {})
    e2_no_tasks = float(e2.get("no_generated_task", 0))
    e7_no_tasks = float(e7.get("no_generated_task", 0))
    e2_late_pass = float(sum(e2.values()))
    e7_late_pass = float(sum(e7.values()))
    measurements = {
        "e2_no_generated_task": e2_no_tasks,
        "e7_no_generated_task": e7_no_tasks,
        "no_generated_task_delta": e7_no_tasks - e2_no_tasks,
        "e2_late_avoidable_pass": e2_late_pass,
        "e7_late_avoidable_pass": e7_late_pass,
        "late_avoidable_pass_delta": e7_late_pass - e2_late_pass,
    }
    if e7_no_tasks > e2_no_tasks and e7_late_pass > e2_late_pass:
        summary = (
            "Validated descriptive root cause: E7 reached more late states with no generated policy task "
            f"({e7_no_tasks:.0f} vs {e2_no_tasks:.0f}) and more late avoidable PASS "
            f"({e7_late_pass:.0f} vs {e2_late_pass:.0f}). Next work must distinguish policy exclusion "
            "from genuine scheduler/task-generation failure."
        )
        return EvidenceVerdict("execution_e7_pass_root_cause", "validated", summary, measurements)
    return EvidenceVerdict(
        "execution_e7_pass_root_cause", "inconclusive",
        "No consistent E7 excess in both no-generated-task and late avoidable-PASS counts; collect more matched traces.",
        measurements,
    )


def verdict_as_dict(verdict: EvidenceVerdict) -> dict[str, Any]:
    return asdict(verdict)
