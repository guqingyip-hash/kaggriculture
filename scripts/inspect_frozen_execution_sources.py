"""Inventory frozen notebook decision surfaces without copying their source."""

from __future__ import annotations

import argparse
import inspect
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from experiment_agents import (
    notebook_adaptive_shop_guard,
    notebook_public_state_multi_route,
    notebook_v16_premium_market,
    notebook_v17_market_storage,
    notebook_v20_adaptive_multiroute,
    notebook_v21_route_portfolio,
)


MODULES = {
    "public_state": notebook_public_state_multi_route._MODULE,
    "shop_guard": notebook_adaptive_shop_guard._MODULE,
    "v16": notebook_v16_premium_market._MODULE,
    "v17": notebook_v17_market_storage._MODULE,
    "v20": notebook_v20_adaptive_multiroute._MODULE,
    "v21": notebook_v21_route_portfolio._MODULE,
}


def function_surface(value) -> dict:
    code = value.__code__
    return {
        "signature": str(inspect.signature(value)),
        "referenced_names": sorted(set(code.co_names)),
        "argument_count": code.co_argcount,
        "local_count": code.co_nlocals,
        "line_count_proxy": max(0, code.co_firstlineno),
    }


def inspect_module(module) -> dict:
    functions = {
        name: function_surface(value)
        for name, value in module.__dict__.items()
        if inspect.isfunction(value) and getattr(value, "__module__", None) == module.__name__
    }
    classes = {
        name: sorted(
            member for member, value in cls.__dict__.items()
            if callable(value) and not member.startswith("__")
        )
        for name, cls in module.__dict__.items()
        if inspect.isclass(cls) and getattr(cls, "__module__", None) == module.__name__
    }
    constants = {}
    for name, value in module.__dict__.items():
        if name.startswith("__") or inspect.isroutine(value) or inspect.isclass(value) or inspect.ismodule(value):
            continue
        if isinstance(value, (str, int, float, bool, type(None))):
            constants[name] = value if not isinstance(value, str) or len(value) < 120 else f"<string:{len(value)}>"
        elif isinstance(value, dict):
            constants[name] = {
                "type": "dict", "length": len(value),
                "sample_keys": [str(key) for key in list(value)[:20]],
            }
        elif isinstance(value, (list, tuple, set)):
            sample = list(value)[:10]
            constants[name] = {
                "type": type(value).__name__, "length": len(value),
                "sample_values": [item if isinstance(item, (str, int, float, bool, type(None))) else f"<{type(item).__name__}>" for item in sample],
            }
    return {"functions": functions, "classes": classes, "constants": constants}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = {
        "schema": "frozen_execution_source_surface_v1",
        "agents": {name: inspect_module(module) for name, module in MODULES.items()},
        "guardrail": "This report inventories decision surfaces and symbols; it does not copy frozen source into the project agent.",
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps({name: {"functions": len(row["functions"]), "classes": len(row["classes"])} for name, row in report["agents"].items()}, indent=2))


if __name__ == "__main__":
    main()
