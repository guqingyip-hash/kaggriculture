"""Evidence-gated research agenda for the offline LLM research loop.

The agenda deliberately controls *which* question is sent to a language
model.  A model may propose mechanisms for a question, but it cannot silently
re-open a completed topic or skip from a proposal to the next stage without
target-domain experimental evidence.
"""

from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import re
from typing import Any


AGENDA_SCHEMA = "research_agenda_v1"
_TERMINAL = {"validated", "rejected", "inconclusive"}


def default_execution_agenda() -> list[dict[str, Any]]:
    """Return the ordered, evidence-gated execution research agenda.

    These topics intentionally begin from the measured E2/E5/E7 result.  They
    do not ask a vague recurring question such as "what should we test next?".
    """
    return [
        {
            "topic_id": "execution_e7_pass_root_cause",
            "layer": "execution",
            "question": (
                "Why does E7_guarded_late_chain increase avoidable PASS after day 15 "
                "relative to E2_transport_chain, and which bounded assignment, reservation, "
                "or transport-threshold changes could reduce that regression without harming "
                "early cash flow?"
            ),
            "status": "pending",
            "depends_on": [],
            "attempt_count": 0,
        },
        {
            "topic_id": "execution_late_chain_repair",
            "layer": "execution",
            "question": (
                "Given the measured root cause of E7 late-chain idle work, which single "
                "execution repair should be tested under fixed V5 policies and matched frozen "
                "opponents: task reservation, chain expiry, routing cost, or transport gating?"
            ),
            "status": "blocked",
            "depends_on": ["execution_e7_pass_root_cause"],
            "attempt_count": 0,
        },
        {
            "topic_id": "execution_cross_policy_generalization",
            "layer": "execution",
            "question": (
                "Does the accepted late-chain repair improve score difference and productive "
                "work across distinct fixed V5 macro policies, rather than only the policy "
                "used to discover it?"
            ),
            "status": "blocked",
            "depends_on": ["execution_late_chain_repair"],
            "attempt_count": 0,
        },
        {
            "topic_id": "macro_reactivation_after_executor_freeze",
            "layer": "macro",
            "question": (
                "With the validated execution profile frozen, which previously weak livestock, "
                "market-storage, or expansion gene combinations become viable under multi-seed "
                "own-score evaluation?"
            ),
            "status": "blocked",
            "depends_on": ["execution_cross_policy_generalization"],
            "attempt_count": 0,
        },
    ]


def ensure_agenda(state: dict[str, Any]) -> dict[str, Any]:
    """Add a versioned agenda without mutating the caller's object."""
    updated = deepcopy(state)
    agenda = updated.get("research_agenda")
    if not isinstance(agenda, dict) or agenda.get("schema") != AGENDA_SCHEMA:
        updated["research_agenda"] = {
            "schema": AGENDA_SCHEMA,
            "topics": default_execution_agenda(),
            "history": [],
        }
    return updated


def _topic_index(state: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {str(topic["topic_id"]): topic for topic in state["research_agenda"]["topics"]}


def _dependencies_resolved(topic: dict[str, Any], topics: dict[str, dict[str, Any]]) -> bool:
    return all(topics.get(str(dependency), {}).get("status") in _TERMINAL for dependency in topic.get("depends_on", []))


def select_next_topic(state: dict[str, Any]) -> dict[str, Any] | None:
    """Return the first eligible topic, or None when evidence is required."""
    prepared = ensure_agenda(state)
    topics = _topic_index(prepared)
    ranked = sorted(
        enumerate(prepared["research_agenda"]["topics"]),
        key=lambda item: (-int(item[1].get("priority", 50)), item[0]),
    )
    for _, topic in ranked:
        if topic.get("status") == "blocked" and _dependencies_resolved(topic, topics):
            topic["status"] = "pending"
        if topic.get("status") == "pending":
            return deepcopy(topic)
    return None


def mark_topic_proposed(state: dict[str, Any], *, topic_id: str, artifact_dir: str) -> dict[str, Any]:
    """Mark a successfully generated proposal as waiting for target evidence."""
    updated = ensure_agenda(state)
    topics = _topic_index(updated)
    topic = topics.get(topic_id)
    if topic is None:
        raise ValueError(f"unknown research topic: {topic_id}")
    if topic.get("status") == "blocked" and _dependencies_resolved(topic, topics):
        topic["status"] = "pending"
    if topic.get("status") != "pending":
        raise ValueError(f"topic {topic_id} is not pending")
    topic["status"] = "awaiting_evidence"
    topic["attempt_count"] = int(topic.get("attempt_count", 0)) + 1
    topic["latest_artifact_dir"] = artifact_dir
    updated["current_research_question"] = topic["question"]
    updated["next_gate"] = f"run and review bounded experiments for {topic_id}, then record validated/rejected/inconclusive evidence"
    updated["research_agenda"]["history"].append({
        "topic_id": topic_id,
        "event": "proposal_generated",
        "artifact_dir": artifact_dir,
        "at": _timestamp(),
    })
    return updated


def add_directed_topic(state: dict[str, Any], *, proposal: dict[str, str]) -> tuple[dict[str, Any], dict[str, Any]]:
    """Add one novel LLM-proposed question without bypassing evidence gates."""
    updated = ensure_agenda(state)
    question = str(proposal.get("question", "")).strip()
    layer = str(proposal.get("target_layer", "")).strip()
    if len(question) < 24 or layer not in {"macro", "execution", "both"}:
        raise ValueError("directed topic needs a specific question and a valid target_layer")
    existing = updated["research_agenda"]["topics"]
    question_terms = _terms(question)
    for topic in existing:
        if _jaccard(question_terms, _terms(str(topic.get("question", "")))) >= 0.70:
            raise ValueError(f"directed topic duplicates existing topic: {topic['topic_id']}")

    evidence_events = [
        event for event in updated["research_agenda"].get("history", [])
        if str(event.get("event", "")).endswith(("_validated", "_rejected", "_inconclusive"))
    ]
    if not evidence_events:
        raise ValueError("record target-domain evidence before asking the director for a new topic")
    anchor = str(evidence_events[-1]["topic_id"])
    topic_id = f"director_{hashlib.sha256(question.encode('utf-8')).hexdigest()[:12]}"
    topic = {
        "topic_id": topic_id,
        "layer": layer,
        "question": question,
        "status": "pending",
        "depends_on": [anchor],
        "attempt_count": 0,
        "priority": 100,
        "origin": "llm_research_director",
        "why_now": str(proposal["why_now"]),
        "success_criterion": str(proposal["success_criterion"]),
        "evidence_needed": str(proposal["evidence_needed"]),
    }
    existing.append(topic)
    updated["research_agenda"]["history"].append({
        "topic_id": topic_id,
        "event": "director_topic_added",
        "based_on": anchor,
        "at": _timestamp(),
    })
    return updated, deepcopy(topic)


def record_topic_outcome(
    state: dict[str, Any], *, topic_id: str, status: str, summary: str,
    evidence_path: str | None = None, allow_direct_evidence: bool = False,
) -> dict[str, Any]:
    """Record target-domain evidence and unlock only dependent topics."""
    if status not in _TERMINAL:
        raise ValueError(f"invalid outcome status: {status}")
    updated = ensure_agenda(state)
    topics = _topic_index(updated)
    topic = topics.get(topic_id)
    if topic is None:
        raise ValueError(f"unknown research topic: {topic_id}")
    direct_evidence = allow_direct_evidence and topic.get("status") == "pending"
    if topic.get("status") != "awaiting_evidence" and not direct_evidence:
        raise ValueError(f"topic {topic_id} is not awaiting evidence")
    topic["status"] = status
    topic["outcome_summary"] = summary
    if evidence_path:
        topic["latest_evidence_path"] = evidence_path
    topic["completed_at"] = _timestamp()
    if status == "rejected":
        memory = updated.setdefault("negative_transfer_memory", [])
        if topic_id not in memory:
            memory.append(topic_id)
    updated["research_agenda"]["history"].append({
        "topic_id": topic_id,
        "event": f"{'direct_evidence' if direct_evidence else 'evidence'}_{status}",
        "summary": summary,
        "evidence_path": evidence_path,
        "at": _timestamp(),
    })
    return updated


def _timestamp() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def _terms(text: str) -> set[str]:
    return {token for token in re.findall(r"[a-z0-9_]+", text.lower()) if len(token) >= 3}


def _jaccard(left: set[str], right: set[str]) -> float:
    if not left or not right:
        return 0.0
    return len(left & right) / len(left | right)
