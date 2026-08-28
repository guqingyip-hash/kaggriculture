"""Collect matched, decision-time labels for the current bootstrap arms.

Use ``--features`` without overriding ``--feature-step`` to attach only the
common step-0 observation.  These records can compare fixed route arms; they
are not permission to train a selector until enough independent seed/opponent
groups have been collected.
"""

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.matched_ablation import run_cli


VARIANTS = {
    "wheat_led_bootstrap": PROJECT_ROOT / "experiment_agents" / "v16_bootstrap_wheat_only.py",
    "full_bootstrap": PROJECT_ROOT / "experiment_agents" / "v16_bootstrap_livestock.py",
    "cow_no_strawberry": PROJECT_ROOT / "experiment_agents" / "v16_cow_no_strawberry.py",
}


if __name__ == "__main__":
    run_cli(VARIANTS, description=__doc__ or "Bootstrap arm dataset")
