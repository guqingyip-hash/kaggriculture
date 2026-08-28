"""Frozen opponent imported from the public-state multi-route notebook."""

from experiment_agents._notebook_freezer import (
    as_one_argument_agent,
    load_writefile_notebook,
)


NOTEBOOK_SHA256 = "b9dd4bf4d80c595c1114945f603fbf3301eacf328c9c8edf9080261a09674fcb"
POLICY_NAME = "FROZEN_NOTEBOOK_PUBLIC_STATE_MULTI_ROUTE"
_MODULE = load_writefile_notebook(
    "adaptive-public-state-multi-route.ipynb",
    NOTEBOOK_SHA256,
    "frozen_public_state_multi_route",
)
agent = as_one_argument_agent(_MODULE)
