"""Frozen opponent imported from the V20 adaptive multi-route notebook."""

from experiment_agents._notebook_freezer import as_one_argument_agent, load_packed_source_notebook


NOTEBOOK_SHA256 = "77e12be1d9632333975f4fb07a86a7561e5630b2cf87454af7c081d786033ea7"
POLICY_NAME = "FROZEN_NOTEBOOK_V20_ADAPTIVE_MULTI_ROUTE"
_MODULE = load_packed_source_notebook(
    "v20-adaptive-r1-multi-route-agent.ipynb",
    NOTEBOOK_SHA256,
    "frozen_v20_adaptive_multiroute",
    "_PACKED_SOURCE",
    "\nsource_bytes = ",
    "base85",
)
agent = as_one_argument_agent(_MODULE)
