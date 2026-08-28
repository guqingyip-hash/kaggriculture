"""Macro-route contracts must retain cash gates and a terminal liquidation."""

import unittest

from farm_agent.stage_contract import cashflow_crop_route, global_task_livestock_route
from farm_agent.state import AgentState


def state(day, money, quadrants=1):
    return AgentState(
        player=0, tiles=[[None]], positions=[(0, 0)], inventories=[], seeds={}, shed={},
        money=money, hires_today=0, day=day, hour=0, market_prices={},
        market_inventory={}, unlocked_shops=(), unlocked_quadrants=("NW",) * quadrants,
    )


class StageContractTests(unittest.TestCase):
    def test_crop_route_protects_opening_before_expansion_gate(self):
        route = cashflow_crop_route()
        self.assertEqual(route.decide(state(2, 3000)).stage.name, "bootstrap")
        self.assertEqual(route.decide(state(9, 5900)).stage.name, "reinvest")
        self.assertEqual(route.decide(state(9, 6000)).stage.name, "expand")

    def test_livestock_route_requires_cash_land_and_calendar(self):
        route = global_task_livestock_route()
        self.assertNotEqual(route.decide(state(9, 20000, 3)).stage.name, "animal_compound")
        self.assertNotEqual(route.decide(state(10, 8400, 2)).stage.name, "animal_compound")
        self.assertEqual(route.decide(state(10, 8500, 2)).stage.name, "animal_compound")

    def test_all_routes_end_in_liquidation(self):
        for route in (cashflow_crop_route(), global_task_livestock_route()):
            self.assertEqual(route.decide(state(27, 1000, 3)).stage.name, "liquidate")
