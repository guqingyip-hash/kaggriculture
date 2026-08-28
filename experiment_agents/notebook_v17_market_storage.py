"""Frozen opponent imported from the V17 10C/4S market-storage notebook."""

from experiment_agents._notebook_freezer import as_one_argument_agent, load_writefile_notebook


NOTEBOOK_SHA256 = "ac60494c9f598623812dee3ba6548e377e2f603f8da1572192d0f4df84ad860e"
POLICY_NAME = "FROZEN_NOTEBOOK_V17_MARKET_STORAGE"
_MODULE = load_writefile_notebook(
    "v17-r1-rc2-high-score-10c-4s-market-storage.ipynb",
    NOTEBOOK_SHA256,
    "frozen_v17_market_storage",
)
agent = as_one_argument_agent(_MODULE)
