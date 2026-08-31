import unittest
from dataclasses import asdict, replace

from farm_agent.execution_genome import (
    E2_EXECUTION_GENOME,
    ExecutionGenome,
    execution_genome_from_dict,
    execution_options,
    repair_execution_genome,
)
from farm_agent.execution_profiles import execution_profile_from_genome
from farm_agent.execution_research import (
    ExecutionMetrics,
    ExecutionProposal,
    execution_gap_gate,
    validate_execution_proposal,
)
from farm_agent.models import CropPlan, FarmPolicy
from farm_agent.tasks import PersistentTaskQueue, Task


class ExecutionGenomeTests(unittest.TestCase):
    def test_repair_bounds_every_gene_and_options_map_every_gene(self):
        raw = ExecutionGenome(-1, 99, -2, 999, -5, 2, 99, 99)
        repaired = repair_execution_genome(raw)
        options = execution_options(repaired)
        self.assertEqual(options.deadline_weight, 0.0)
        self.assertEqual(options.travel_cost_weight, 20.0)
        self.assertEqual(options.persistent_task_bonus, 250.0)
        self.assertEqual(options.day_end_feasibility_margin, 6)
        self.assertEqual(options.chain_commitment_hours, 12)
        self.assertTrue(options.reserve_targets)

    def test_dict_contract_rejects_missing_fields(self):
        values = asdict(E2_EXECUTION_GENOME)
        values.pop("deadline_weight")
        with self.assertRaises(ValueError):
            execution_genome_from_dict(values)

    def test_custom_profile_does_not_mutate_macro_policy(self):
        policy = FarmPolicy((CropPlan("WHEAT", 2, 10, 4, 20),))
        genome = replace(E2_EXECUTION_GENOME, task_switch_penalty=23.0)
        effective = execution_profile_from_genome(genome).prepare_policy(policy)
        self.assertEqual(policy.execution.task_switch_penalty, 0.0)
        self.assertEqual(effective.execution.task_switch_penalty, 23.0)
        self.assertEqual(effective.crops, policy.crops)

    def test_travel_weight_changes_real_task_assignment(self):
        queue = PersistentTaskQueue()
        queue.tasks = {
            "far": Task("far", "HARVEST", (4, 4), 100, 120.0, ("HARVEST",)),
            "near": Task("near", "WATER", (0, 1), 100, 80.0, ("WATER",)),
        }
        low_cost = queue.assign(
            positions=[(0, 0)], current_step=0, persistent_bonus=0,
            travel_cost_weight=1.0,
        )
        self.assertEqual(low_cost[0].task_id, "far")
        queue.assignments.clear()
        queue.assignment_started_steps.clear()
        high_cost = queue.assign(
            positions=[(0, 0)], current_step=0, persistent_bonus=0,
            travel_cost_weight=12.0,
        )
        self.assertEqual(high_cost[0].task_id, "near")

    def test_deadline_weight_changes_real_task_assignment(self):
        queue = PersistentTaskQueue()
        queue.tasks = {
            "valuable": Task("valuable", "HARVEST", (0, 1), 100, 120.0, ("HARVEST",)),
            "urgent": Task("urgent", "WATER", (1, 0), 1, 20.0, ("WATER",)),
        }
        value_first = queue.assign(
            positions=[(0, 0)], current_step=0, persistent_bonus=0,
            deadline_weight=0.1,
        )
        self.assertEqual(value_first[0].task_id, "valuable")
        queue.assignments.clear()
        queue.assignment_started_steps.clear()
        urgent_first = queue.assign(
            positions=[(0, 0)], current_step=0, persistent_bonus=0,
            deadline_weight=2.0,
        )
        self.assertEqual(urgent_first[0].task_id, "urgent")


class ExecutionResearchGateTests(unittest.TestCase):
    def metrics(self, **changes):
        values = dict(
            mean_score=50_000, worst_seed_score=42_000, score_stddev=3_000,
            delta_vs_e2=2_000, agent_error_turns=0,
            effective_task_completion_rate=0.85, avoidable_pass_hours=10,
            travel_hours=500, deadline_misses=0, reservation_conflicts=0,
            stranded_inventory_value=100, action_chain_completion_rate=0.8,
            plan_realization_gap=0.1,
        )
        values.update(changes)
        return ExecutionMetrics(**values)

    def test_gate_separates_macro_and_execution_failure(self):
        self.assertEqual(execution_gap_gate(self.metrics()), "macro")
        self.assertEqual(
            execution_gap_gate(self.metrics(plan_realization_gap=0.4)),
            "execution",
        )
        self.assertEqual(
            execution_gap_gate(
                self.metrics(mean_score=20_000, deadline_misses=3),
                expected_macro_score=50_000,
            ),
            "repair_execution_first",
        )

    def test_proposal_requires_control_and_legal_genes(self):
        proposal = ExecutionProposal(
            "value_gated_transport", "transport interruption",
            ("transport_value_threshold",), ("high value first",),
            ("E2 baseline", "always finish"), ("cash falls",),
        )
        validate_execution_proposal(
            proposal, legal_genes=set(asdict(E2_EXECUTION_GENOME))
        )
        with self.assertRaises(ValueError):
            validate_execution_proposal(
                replace(proposal, proposed_execution_genes=("unknown",)),
                legal_genes=set(asdict(E2_EXECUTION_GENOME)),
            )


if __name__ == "__main__":
    unittest.main()
