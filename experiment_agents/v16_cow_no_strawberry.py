"""Causal arm: staged cows with strawberry removed from the crop portfolio."""

from farm_agent.optimization import OptimizationConfig, optimization_agent

CONFIG = OptimizationConfig(
    allow_v16_bootstrap=True,
    v16_bootstrap_variant="cow_no_strawberry",
    forced_candidate_name="v16_bootstrap_livestock",
)


def agent(obs):
    return optimization_agent(obs, config=CONFIG)
