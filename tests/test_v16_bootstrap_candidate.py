"""Contract coverage for the isolated V16-inspired bootstrap candidate."""

import unittest

from farm_agent.optimization import OptimizationConfig, optimization_decision


def observation():
    return {
        "player": 0,
        "step": 0,
        "day": 0,
        "hour": 0,
        "farms": [
            {
                "money": 3000,
                "farmer": [4, 4],
                "hands": [],
                "tiles": [[None for _ in range(5)] for _ in range(5)],
                "hires_today": 0,
                "unlocked_quadrants": ["NW"],
            },
            {"money": 3000, "farmer": [4, 4], "hands": [],
             "tiles": [[None for _ in range(5)] for _ in range(5)]},
        ],
        "private": {"shed": {}, "seeds": {}, "inventories": [{}]},
        "market": {"prices": {}, "inventory": {}},
        "town": {"unlocked_shops": []},
    }


class V16BootstrapCandidateTests(unittest.TestCase):
    def test_forced_candidate_is_selected_and_emits_legal_action_shape(self):
        action, selected, _, _ = optimization_decision(
            observation(),
            config=OptimizationConfig(
                allow_v16_bootstrap=True,
                forced_candidate_name="v16_bootstrap_livestock",
            ),
        )
        self.assertEqual(selected.name, "v16_bootstrap_livestock")
        self.assertIn("farmer", action)
        self.assertIn("hands", action)
        self.assertIn("market", action)

    def test_disabled_forced_candidate_fails_loudly(self):
        with self.assertRaisesRegex(ValueError, "not enabled"):
            optimization_decision(
                observation(),
                config=OptimizationConfig(
                    forced_candidate_name="v16_bootstrap_livestock",
                ),
            )

    def test_variant_is_exposed_to_the_forced_candidate(self):
        _, selected, _, _ = optimization_decision(
            observation(),
            config=OptimizationConfig(
                allow_v16_bootstrap=True,
                v16_bootstrap_variant="one_quadrant",
                forced_candidate_name="v16_bootstrap_livestock",
            ),
        )
        self.assertEqual(selected.policy.land.target_quadrants, 1)
