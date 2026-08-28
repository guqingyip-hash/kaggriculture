"""Ablation: retain herd/land schedule but remove crop diversification."""

from farm_agent.optimization import OptimizationConfig, optimization_agent


CONFIG = OptimizationConfig(
    allow_v16_bootstrap=True,
    v16_bootstrap_variant="wheat_only",
    forced_candidate_name="v16_bootstrap_livestock",
)


def agent(obs):
    return optimization_agent(obs, config=CONFIG)
