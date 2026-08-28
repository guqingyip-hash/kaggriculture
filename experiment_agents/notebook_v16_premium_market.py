"""Frozen opponent imported from the V16 8C/4S premium-market notebook."""

from experiment_agents._notebook_freezer import as_one_argument_agent, load_writefile_notebook


NOTEBOOK_SHA256 = "b2022324d441ef2c2dc7a7b8acd6b4790601e1b226def1996408c8d8fe4c7dc0"
POLICY_NAME = "FROZEN_NOTEBOOK_V16_PREMIUM_MARKET"
_MODULE = load_writefile_notebook(
    "v111-8c4s-economic-core-premium-lead.ipynb",
    NOTEBOOK_SHA256,
    "frozen_v16_premium_market",
)
agent = as_one_argument_agent(_MODULE)
