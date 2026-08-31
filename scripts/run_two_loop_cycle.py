"""Run one or more fully checkpointed two-loop research cycles.

The round runner is intentionally injected.  A runner is a Python callable
specified as ``module:function`` and must return a ``RoundResult`` (or a dict
with the same fields).  This keeps the controller independent of any one
historical EA script and prevents silently evaluating the wrong schema.
"""

from __future__ import annotations

import argparse
import importlib
import json
import os
from pathlib import Path
import sys
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from farm_agent.dual_loop_orchestrator import (
    CycleManifest,
    CycleState,
    LLMReviewAgent,
    ReviewDecision,
    RoundResult,
    TwoLoopResearchOrchestrator,
    default_review,
)
from farm_agent.research_agents import OpenAICompatibleJsonModel


def load_callable(spec: str) -> Callable[..., Any]:
    if ":" not in spec:
        raise ValueError("callable must use module:function syntax")
    module_name, function_name = spec.split(":", 1)
    function = getattr(importlib.import_module(module_name), function_name, None)
    if not callable(function):
        raise ValueError(f"callable not found: {spec}")
    return function


def adapt_runner(function: Callable[..., Any]) -> Callable[..., RoundResult]:
    def runner(round_name: str, manifest: CycleManifest, state: CycleState) -> RoundResult:
        value = function(round_name, manifest, state)
        if isinstance(value, RoundResult):
            return value
        if isinstance(value, dict):
            return RoundResult(**value)
        raise TypeError("round runner must return RoundResult or a matching dict")
    return runner


def load_manifest(path: Path) -> CycleManifest:
    return CycleManifest.from_dict(json.loads(path.read_text(encoding="utf-8")))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--runner", required=True, help="module:function round runner")
    parser.add_argument("--state", type=Path, help="checkpoint path; defaults to manifest output_dir/cycle_state.json")
    parser.add_argument("--review-llm", action="store_true", help="use the configured OpenAI-compatible model for final review")
    args = parser.parse_args()

    manifest = load_manifest(args.manifest)
    state_path = args.state or Path(manifest.output_dir) / "cycle_state.json"
    review = None
    if args.review_llm:
        values = {name: os.environ.get(name, "") for name in ("RESEARCH_LLM_BASE_URL", "RESEARCH_LLM_API_KEY", "RESEARCH_LLM_MODEL")}
        if not all(values.values()):
            parser.error("--review-llm requires RESEARCH_LLM_BASE_URL, RESEARCH_LLM_API_KEY and RESEARCH_LLM_MODEL")
        review = LLMReviewAgent(OpenAICompatibleJsonModel(
            base_url=values["RESEARCH_LLM_BASE_URL"],
            api_key=values["RESEARCH_LLM_API_KEY"],
            model=values["RESEARCH_LLM_MODEL"],
        ))
    controller = TwoLoopResearchOrchestrator(runner=adapt_runner(load_callable(args.runner)), review=review or default_review)
    state = CycleState.load(state_path) if state_path.exists() else None
    result = controller.run_cycle(manifest, state=state, state_path=state_path)
    print(json.dumps({
        "cycle_id": result.cycle_id,
        "status": result.status,
        "phase": result.phase,
        "completed_rounds": result.completed_rounds,
        "stop_reason": result.stop_reason,
        "state": str(state_path.resolve()),
    }, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
