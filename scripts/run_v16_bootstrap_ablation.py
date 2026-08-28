"""Matched A/B test for the trace-derived staged livestock bootstrap.

The candidate is deliberately evaluated as a separate file against the exact
same opponent, seed, and seat conditions as the promoted agent.  It cannot
silently affect a submission until it clears that gate.
"""

import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.matched_ablation import run_cli


VARIANTS = {
    "promoted_baseline": PROJECT_ROOT / "main.py",
    "v16_bootstrap_livestock": (
        PROJECT_ROOT / "experiment_agents" / "v16_bootstrap_livestock.py"
    ),
}


if __name__ == "__main__":
    run_cli(VARIANTS, description=__doc__ or "V16 bootstrap ablation")
