"""Run one offline two-agent ETO reflection cycle.

Environment variables:
  RESEARCH_LLM_BASE_URL  e.g. a provider's OpenAI-compatible /v1 endpoint
  RESEARCH_LLM_API_KEY
  RESEARCH_LLM_MODEL
"""

from __future__ import annotations

import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from farm_agent.dual_agent_research_loop import DualAgentResearchLoop
from farm_agent.mechanism_probes import build_mechanism_probes
from farm_agent.research_agenda import add_directed_topic, ensure_agenda, mark_topic_proposed, record_topic_outcome, select_next_topic
from farm_agent.research_evidence import judge_evidence_report, verdict_as_dict
from farm_agent.research_stop_gate import apply_candidate_stop_gate, ensure_research_control, is_paused, resume_research
from farm_agent.research_agents import (
    ArxivSearchBackend,
    GitHubRepositorySearchBackend,
    JsonSourceBackend,
    MechanismExtractorAgent,
    OpenAICompatibleJsonModel,
    ResearchDirectorAgent,
    SourceScoutAgent,
)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--state", type=Path, default=Path("docs/RESEARCH_STATE.json"))
    parser.add_argument("--local-source-bank", type=Path)
    parser.add_argument("--disable-arxiv", action="store_true")
    parser.add_argument("--disable-github", action="store_true")
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--research-question", help="Manual one-off override. Normal runs choose the next evidence-gated agenda topic.")
    parser.add_argument("--record-topic-outcome", metavar="TOPIC_ID", help="Record evidence for a proposed agenda topic and exit.")
    parser.add_argument("--outcome-status", choices=("validated", "rejected", "inconclusive"))
    parser.add_argument("--outcome-summary")
    parser.add_argument("--ingest-evidence-report", type=Path, help="Read a structured local report, apply its deterministic topic gate, and record the result.")
    parser.add_argument("--topic-id", help="Agenda topic for --ingest-evidence-report; defaults to the only awaiting-evidence topic.")
    parser.add_argument("--ask-research-director", action="store_true", help="Ask the LLM to add one evidence-grounded next agenda question after recording an outcome.")
    parser.add_argument("--resume-research", action="store_true", help="Resume a cycle paused by the >=120k candidate-discovery gate.")
    parser.add_argument(
        "--v5-aggregate", type=Path,
        default=Path("runs/staged_capacity_v5/v5_long_aggregate_53000.json"),
        help="Completed V5 aggregate whose robust leader anchors bounded probes.",
    )
    args = parser.parse_args()
    state = ensure_research_control(ensure_agenda(json.loads(args.state.read_text(encoding="utf-8"))))
    if args.resume_research:
        state = resume_research(state)
        args.state.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")
        print(json.dumps({"state": str(args.state.resolve()), "research_status": "active"}, indent=2))
        return
    if is_paused(state):
        parser.error("research is paused by the candidate-discovery gate; inspect RESEARCH_STATE.json and use --resume-research after human review")
    if args.record_topic_outcome and args.ingest_evidence_report:
        parser.error("use either --record-topic-outcome or --ingest-evidence-report")
    recorded_topic = None
    recorded_status = None
    if args.ingest_evidence_report:
        awaiting = [
            topic for topic in state["research_agenda"]["topics"]
            if topic.get("status") == "awaiting_evidence"
        ]
        topic_id = args.topic_id or (awaiting[0]["topic_id"] if len(awaiting) == 1 else None)
        if not topic_id:
            parser.error("--ingest-evidence-report requires --topic-id unless exactly one topic is awaiting evidence")
        report = json.loads(args.ingest_evidence_report.read_text(encoding="utf-8"))
        state, stop_event = apply_candidate_stop_gate(
            state, report=report, report_path=args.ingest_evidence_report,
        )
        if stop_event is not None:
            args.state.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")
            print(json.dumps({"candidate_discovery_stop": stop_event, "state": str(args.state.resolve())}, indent=2, ensure_ascii=False))
            return
        verdict = judge_evidence_report(topic_id=topic_id, report=report)
        state = record_topic_outcome(
            state, topic_id=topic_id, status=verdict.status, summary=verdict.summary,
            evidence_path=str(args.ingest_evidence_report.resolve()), allow_direct_evidence=True,
        )
        recorded_topic, recorded_status = topic_id, verdict.status
        print(json.dumps({"evidence_verdict": verdict_as_dict(verdict)}, indent=2, ensure_ascii=False))
    elif args.record_topic_outcome:
        if not args.outcome_status or not args.outcome_summary:
            parser.error("--record-topic-outcome requires --outcome-status and --outcome-summary")
        state = record_topic_outcome(
            state,
            topic_id=args.record_topic_outcome,
            status=args.outcome_status,
            summary=args.outcome_summary,
        )
        recorded_topic, recorded_status = args.record_topic_outcome, args.outcome_status
    elif args.ask_research_director:
        history = state["research_agenda"].get("history", [])
        if not any(str(event.get("event", "")).endswith(("_validated", "_rejected", "_inconclusive")) for event in history):
            parser.error("--ask-research-director requires newly recorded or existing target-domain evidence")
    if recorded_topic and not args.ask_research_director:
        args.state.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")
        print(json.dumps({"state": str(args.state.resolve()), "recorded_topic": recorded_topic, "status": recorded_status}, indent=2))
        return
    if args.ask_research_director:
        base_url = os.environ.get("RESEARCH_LLM_BASE_URL", "")
        api_key = os.environ.get("RESEARCH_LLM_API_KEY", "")
        model_name = os.environ.get("RESEARCH_LLM_MODEL", "")
        if not all((base_url, api_key, model_name)):
            parser.error("set RESEARCH_LLM_BASE_URL, RESEARCH_LLM_API_KEY and RESEARCH_LLM_MODEL")
        proposal = ResearchDirectorAgent(OpenAICompatibleJsonModel(base_url=base_url, api_key=api_key, model=model_name)).run(state)
        state, topic = add_directed_topic(state, proposal=proposal)
        args.state.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")
        print(json.dumps({"state": str(args.state.resolve()), "director_topic": topic}, indent=2, ensure_ascii=False))
        return
    topic = None
    if args.research_question:
        state = {**state, "current_research_question": args.research_question}
    else:
        topic = select_next_topic(state)
        if topic is None:
            parser.error("no pending research agenda topic; record evidence for the current topic before starting another LLM cycle")
        state = {**state, "current_research_question": topic["question"], "current_research_topic_id": topic["topic_id"]}
    base_url = os.environ.get("RESEARCH_LLM_BASE_URL", "")
    api_key = os.environ.get("RESEARCH_LLM_API_KEY", "")
    model_name = os.environ.get("RESEARCH_LLM_MODEL", "")
    if not all((base_url, api_key, model_name)):
        parser.error("set RESEARCH_LLM_BASE_URL, RESEARCH_LLM_API_KEY and RESEARCH_LLM_MODEL")
    backends = []
    if args.local_source_bank:
        backends.append(JsonSourceBackend(args.local_source_bank))
    if not args.disable_arxiv:
        backends.append(ArxivSearchBackend())
    if not args.disable_github:
        backends.append(GitHubRepositorySearchBackend(os.environ.get("GITHUB_TOKEN")))
    if not backends:
        parser.error("enable arXiv or provide --local-source-bank")
    model = OpenAICompatibleJsonModel(base_url=base_url, api_key=api_key, model=model_name)
    loop = DualAgentResearchLoop(
        SourceScoutAgent(model, tuple(backends)),
        MechanismExtractorAgent(model),
    )
    output = args.output_dir or Path("runs/research_agent") / datetime.now().strftime("%Y%m%d_%H%M%S")
    artifacts = loop.run(research_state=state, output_dir=output)
    if topic is not None:
        state = mark_topic_proposed(state, topic_id=topic["topic_id"], artifact_dir=str(output.resolve()))
        args.state.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")
    paths = {key: str(value.resolve()) for key, value in artifacts.__dict__.items()}
    if args.v5_aggregate.exists():
        aggregate = json.loads(args.v5_aggregate.read_text(encoding="utf-8"))
        incumbent = max(aggregate["rows"], key=lambda row: float(row["risk_adjusted_score"]))["genome"]
        manifest = json.loads(artifacts.experiments.read_text(encoding="utf-8"))
        macro_probes, execution_probes = build_mechanism_probes(manifest, incumbent)
        macro_path, execution_path = output / "macro_probes.json", output / "execution_probes.json"
        macro_path.write_text(json.dumps(macro_probes, indent=2), encoding="utf-8")
        execution_path.write_text(json.dumps(execution_probes, indent=2), encoding="utf-8")
        paths.update({"macro_probes": str(macro_path.resolve()), "execution_probes": str(execution_path.resolve())})
    print(json.dumps(paths, indent=2))


if __name__ == "__main__":
    main()
