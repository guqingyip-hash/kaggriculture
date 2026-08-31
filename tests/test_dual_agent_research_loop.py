import json
from pathlib import Path
import tempfile
import unittest

from farm_agent.dual_agent_research_loop import DualAgentResearchLoop
from farm_agent.research_agenda import add_directed_topic, ensure_agenda, mark_topic_proposed, record_topic_outcome, select_next_topic
from farm_agent.research_agents import MechanismExtractorAgent, SourceDocument, SourceScoutAgent


class FakeModel:
    def complete_json(self, *, system, task, payload):
        if "SourceScoutAgent" in system:
            return {"queries": [{"query": "staged resource allocation", "purpose": "cash-safe expansion", "target_layer": "macro"}]}
        source_id = payload["sources"][0]["source_id"]
        return {"mechanism_cards": [{
            "mechanism_id": "cash_gated_ramp",
            "name": "Cash-gated staged expansion",
            "source_ids": [source_id],
            "source_domain": "resource allocation",
            "mechanism_claim": "Release capacity only after liquidity recovers.",
            "target_layer": "macro",
            "target_mapping": "Ablate the V5 cash gate under a fixed executor.",
            "proposed_genes": ["minimum_cash_for_next_ramp"],
            "parameter_values": {"minimum_cash_for_next_ramp": [500, 1000, 1500]},
            "required_context": ["fixed E2", "matched seeds"],
            "expected_observations": ["fewer mid-game cash collapses"],
            "required_controls": ["incumbent V5 genome"],
            "failure_conditions": ["risk-adjusted cash does not improve"],
            "transfer_risk": 0.25,
            "relevance_score": 0.85,
            "requires_code_change": False,
        }]}


class FakeBackend:
    backend_id = "fixture"

    def search(self, query, *, limit):
        return [SourceDocument("source-1", "paper", "Staged allocation", "https://example.test/1", "Liquidity gates capacity.", {"query": query})]


class DualAgentResearchLoopTests(unittest.TestCase):
    def test_agenda_advances_only_after_evidence_and_never_repeats_proposal(self):
        state = ensure_agenda({"negative_transfer_memory": []})
        first = select_next_topic(state)
        self.assertEqual(first["topic_id"], "execution_e7_pass_root_cause")

        state = mark_topic_proposed(state, topic_id=first["topic_id"], artifact_dir="runs/example")
        self.assertIsNone(select_next_topic(state))

        state = record_topic_outcome(state, topic_id=first["topic_id"], status="rejected", summary="No safe repair found.")
        second = select_next_topic(state)
        self.assertEqual(second["topic_id"], "execution_late_chain_repair")
        self.assertIn(first["topic_id"], state["negative_transfer_memory"])

    def test_director_topic_requires_evidence_and_is_prioritized_when_novel(self):
        state = ensure_agenda({"negative_transfer_memory": []})
        first = select_next_topic(state)
        state = mark_topic_proposed(state, topic_id=first["topic_id"], artifact_dir="runs/example")
        state = record_topic_outcome(state, topic_id=first["topic_id"], status="inconclusive", summary="Trace needs a narrower hypothesis.")
        state, directed = add_directed_topic(state, proposal={
            "question": "Does worker-specific task expiry after day 15 reduce E7 idle time without delaying harvest?",
            "target_layer": "execution",
            "why_now": "The late-chain trace shows unresolved idle work.",
            "success_criterion": "Lower avoidable PASS and non-negative matched score difference.",
            "evidence_needed": "Matched E2/E7 trace panel across held-out seeds.",
        })
        self.assertEqual(select_next_topic(state)["topic_id"], directed["topic_id"])

    def test_direct_report_can_close_a_seed_topic_without_manual_text_entry(self):
        state = ensure_agenda({"negative_transfer_memory": []})
        state = record_topic_outcome(
            state,
            topic_id="execution_e7_pass_root_cause",
            status="inconclusive",
            summary="Structured trace did not establish a root cause.",
            evidence_path="reports/example.json",
            allow_direct_evidence=True,
        )
        topic = state["research_agenda"]["topics"][0]
        self.assertEqual(topic["status"], "inconclusive")
        self.assertEqual(topic["latest_evidence_path"], "reports/example.json")

    def test_missing_descriptive_source_domain_does_not_discard_valid_card(self):
        model = FakeModel()
        source = SourceScoutAgent(model, (FakeBackend(),)).run({"negative_transfer_memory": []})
        result = model.complete_json(system="MechanismExtractorAgent", task="fixture", payload={"sources": source["sources"]})
        result["mechanism_cards"][0].pop("source_domain")

        class MissingDomainModel:
            def complete_json(self, *, system, task, payload):
                return result

        card_artifact = MechanismExtractorAgent(MissingDomainModel()).run(source, {"negative_transfer_memory": []})
        self.assertEqual(card_artifact["mechanism_cards"][0]["source_domain"], "unspecified")

    def test_two_agents_compile_one_safe_parameter_experiment(self):
        loop = DualAgentResearchLoop(
            SourceScoutAgent(FakeModel(), (FakeBackend(),)),
            MechanismExtractorAgent(FakeModel()),
        )
        with tempfile.TemporaryDirectory() as directory:
            artifacts = loop.run(research_state={"negative_transfer_memory": []}, output_dir=Path(directory))
            decision = json.loads(artifacts.decision.read_text(encoding="utf-8"))
            manifest = json.loads(artifacts.experiments.read_text(encoding="utf-8"))
        self.assertEqual(decision["next_state"], "ready_for_bounded_experiment_generation")
        self.assertEqual(len(manifest["automatic_parameter_experiments"]), 1)
        self.assertEqual(manifest["code_review_required"], [])

    def test_new_unknown_gene_is_held_for_code_review(self):
        model = FakeModel()
        source = SourceScoutAgent(model, (FakeBackend(),)).run({"negative_transfer_memory": []})
        card_artifact = MechanismExtractorAgent(model).run(source, {"negative_transfer_memory": []})
        card_artifact["mechanism_cards"][0]["proposed_genes"] = ["new_scheduler_operator"]
        card_artifact["mechanism_cards"][0]["parameter_values"] = {"new_scheduler_operator": [1]}
        card_artifact["mechanism_cards"][0]["requires_code_change"] = True
        from farm_agent.mechanism_transfer import compile_mechanism_experiments
        from farm_agent.research_agents import _card_from_dict
        manifest = compile_mechanism_experiments(tuple(_card_from_dict(row) for row in card_artifact["mechanism_cards"]))
        self.assertEqual(len(manifest["code_review_required"]), 1)
        self.assertEqual(manifest["automatic_parameter_experiments"], [])


if __name__ == "__main__":
    unittest.main()
