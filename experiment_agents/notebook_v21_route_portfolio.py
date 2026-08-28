"""Frozen opponent imported from the V21 public-state route-portfolio notebook."""

from experiment_agents._notebook_freezer import as_one_argument_agent, load_packed_source_notebook


NOTEBOOK_SHA256 = "a6d1a9e10e40c86f2a1e4192f2d2d68d735f7d0c62351d57b1ef681e9ed414bd"
POLICY_NAME = "FROZEN_NOTEBOOK_V21_ROUTE_PORTFOLIO"
_MODULE = load_packed_source_notebook(
    "v21-r1-public-state-route-portfolio.ipynb",
    NOTEBOOK_SHA256,
    "frozen_v21_route_portfolio",
    "PAYLOAD",
    "\nsource = ",
    "base64",
)
agent = as_one_argument_agent(_MODULE)
