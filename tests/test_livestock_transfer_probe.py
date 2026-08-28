"""Contract checks for ETO source-prior generation."""

import random
import unittest

from scripts.generate_livestock_transfer_probe import ARM_DESCRIPTIONS, sample_arm


class LivestockTransferProbeTests(unittest.TestCase):
    def test_every_arm_generates_a_legal_genome(self):
        for index, arm in enumerate(ARM_DESCRIPTIONS):
            genome = sample_arm(arm, random.Random(index))
            self.assertGreaterEqual(genome.cows, 3)
            self.assertGreaterEqual(genome.sheep, 3)
            self.assertLessEqual(genome.wheat_plots + genome.melon_plots, genome.target_quadrants * 25)

    def test_target_only_control_is_available(self):
        self.assertIn("target_only", ARM_DESCRIPTIONS)
        genome = sample_arm("target_only", random.Random(42))
        self.assertIsNotNone(genome)
