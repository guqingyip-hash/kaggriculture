"""Ablation: retain the livestock opening but never add cows after day 4."""

from farm_agent.optimization import OptimizationConfig, optimization_agent


CONFIG = OptimizationConfig(
    allow_v16_bootstrap=True,
    v16_bootstrap_variant="no_cow_ramp",
    forced_candidate_name="v16_bootstrap_livestock",
)


def agent(obs):
    return optimization_agent(obs, config=CONFIG)
