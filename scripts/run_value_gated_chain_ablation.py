"""Matched production versus value-gated task-chain ablation."""

from matched_ablation import PROJECT_ROOT, run_cli


VARIANTS = {
    "daily_selector": PROJECT_ROOT / "main.py",
    "value_gated_chains": (
        PROJECT_ROOT / "experiment_agents" / "value_gated_chains.py"
    ),
}


if __name__ == "__main__":
    run_cli(VARIANTS, description=__doc__ or "Value-gated chain ablation")
