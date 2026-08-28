"""Matched daily-selector versus three-day commitment ablation."""

from matched_ablation import PROJECT_ROOT, run_cli


VARIANTS = {
    "daily_selector": PROJECT_ROOT / "main.py",
    "committed_3d": PROJECT_ROOT / "experiment_agents" / "committed_optimizer.py",
}


if __name__ == "__main__":
    run_cli(VARIANTS, description=__doc__ or "Commitment ablation")
