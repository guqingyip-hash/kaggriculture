"""Isolated experiment: trace-derived staged 1C/1S livestock bootstrap.

This is intentionally not a submission entry point.  It keeps the standard
controller and executor but forces one measured macro-policy so its causal
value can be evaluated against the promoted baseline.
"""

from farm_agent.optimization import OptimizationConfig, optimization_agent


CONFIG = OptimizationConfig(
    allow_v16_bootstrap=True,
    forced_candidate_name="v16_bootstrap_livestock",
)


def agent(obs):
    return optimization_agent(obs, config=CONFIG)
