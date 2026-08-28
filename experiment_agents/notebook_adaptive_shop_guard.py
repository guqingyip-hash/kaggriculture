"""Frozen opponent imported from the adaptive-shop-guard notebook."""

from experiment_agents._notebook_freezer import (
    as_one_argument_agent,
    load_blob_notebook,
)


NOTEBOOK_SHA256 = "4e80f17048c10dea359737ba28bec4f18405aa21cf19fa7dd1eb5a7430ce9ee8"
POLICY_NAME = "FROZEN_NOTEBOOK_ADAPTIVE_SHOP_GUARD"
_MODULE = load_blob_notebook(
    "adaptive-shop-guard.ipynb",
    NOTEBOOK_SHA256,
    "frozen_adaptive_shop_guard",
)
agent = as_one_argument_agent(_MODULE)
