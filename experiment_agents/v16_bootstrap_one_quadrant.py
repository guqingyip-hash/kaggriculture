"""Ablation: retain the staged herd but prohibit additional land purchases."""

from farm_agent.optimization import OptimizationConfig, optimization_agent


CONFIG = OptimizationConfig(
    allow_v16_bootstrap=True,
    v16_bootstrap_variant="one_quadrant",
    forced_candidate_name="v16_bootstrap_livestock",
)


def agent(obs):
    return optimization_agent(obs, config=CONFIG)
