"""K011 candidate: retain the conservative opening, then exit before day 8.

Gate 26 found that removing the capital-conservative candidate entirely (or
after day 0) breaks the opening trajectory, while day 8 is its concentrated
failure phase.  This is deliberately a frozen candidate wrapper: it changes
only candidate availability, leaving observation, execution, and validation
identical to K009.
"""

from farm_agent.optimization import OptimizationConfig, optimization_agent


CONFIG = OptimizationConfig(conservative_last_day=7)

POLICY_NAME = "K011_CONSERVATIVE_EXIT_BEFORE_DAY8"


def agent(obs):
    """Allow the conservative trajectory through day 7, never from day 8."""
    return optimization_agent(obs, config=CONFIG)
