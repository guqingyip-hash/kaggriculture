"""Causal ablation of the strawberry and cow/milk champion income sources."""

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.matched_ablation import run_cli


VARIANTS = {
    "wheat_led_baseline": PROJECT_ROOT / "experiment_agents" / "v16_bootstrap_wheat_only.py",
    "strawberry_milk": PROJECT_ROOT / "experiment_agents" / "v16_strawberry_milk.py",
    "strawberry_no_cow": PROJECT_ROOT / "experiment_agents" / "v16_strawberry_no_cow.py",
    "cow_no_strawberry": PROJECT_ROOT / "experiment_agents" / "v16_cow_no_strawberry.py",
}


if __name__ == "__main__":
    run_cli(VARIANTS, description=__doc__ or "Strawberry/milk ablation")
