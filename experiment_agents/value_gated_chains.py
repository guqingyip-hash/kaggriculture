"""Experimental value-gated task-chain scheduler; not a submission entry point."""

from farm_agent.models import VALUE_GATED_CHAIN_EXECUTION
from farm_agent.optimization import OptimizationConfig, optimization_agent


POLICY_NAME = "VALUE_GATED_ACTION_CHAINS"
CONFIG = OptimizationConfig(execution=VALUE_GATED_CHAIN_EXECUTION)


def agent(obs):
    """Keep the production selector, changing only global task ordering."""
    return optimization_agent(obs, config=CONFIG)
