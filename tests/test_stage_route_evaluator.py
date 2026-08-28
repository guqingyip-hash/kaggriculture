"""Keep the route evaluator as an explicit macro-policy compiler."""

import unittest
from unittest.mock import patch

from farm_agent.stage_contract import cashflow_crop_route
from scripts.evaluate_stage_routes import route_agent


def observation():
    return {
        "player": 0, "step": 0, "day": 0, "hour": 0,
        "farms": [{"money": 3000, "farmer": [0, 0], "hands": [], "tiles": [[None]], "unlocked_quadrants": ["NW"]},
                  {"money": 3000, "farmer": [0, 0], "hands": [], "tiles": [[None]]}],
        "private": {"seeds": {}, "shed": {}, "inventories": []}, "market": {"prices": {}, "inventory": {}},
    }


class StageRouteEvaluatorTests(unittest.TestCase):
    def test_compiled_route_uses_stage_policy_not_main_entrypoint(self):
        with patch("scripts.evaluate_stage_routes.act_with_policy", return_value={"farmer": ["PASS"], "hands": [], "market": []}) as action:
            result = route_agent(cashflow_crop_route())(observation())
        self.assertEqual(result["farmer"], ["PASS"])
        self.assertEqual(action.call_args.args[2].crops[0].crop, "WHEAT")
