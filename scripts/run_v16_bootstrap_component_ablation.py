"""Matched component ablation for the V16-inspired staged bootstrap."""

import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.matched_ablation import run_cli


VARIANTS = {
    "full_bootstrap": PROJECT_ROOT / "experiment_agents" / "v16_bootstrap_livestock.py",
    "no_cow_ramp": PROJECT_ROOT / "experiment_agents" / "v16_bootstrap_no_cow_ramp.py",
    "one_quadrant": PROJECT_ROOT / "experiment_agents" / "v16_bootstrap_one_quadrant.py",
    "wheat_only": PROJECT_ROOT / "experiment_agents" / "v16_bootstrap_wheat_only.py",
}


if __name__ == "__main__":
    run_cli(VARIANTS, description=__doc__ or "V16 bootstrap components")
