import unittest

from farm_agent.research_domain import (
    ResearchDomainKey,
    bind_artifact,
    require_compatible_artifact,
)


class ResearchDomainTests(unittest.TestCase):
    def domain(self, executor="E2_transport_chain"):
        return ResearchDomainKey(
            "unified_v2", "compiler_v1", "execution_v1", executor,
            "own_cash_v1", "kaggle-environments-1.32.7",
        )

    def test_domain_id_is_stable_and_mismatch_is_rejected(self):
        artifact = bind_artifact({"kind": "surrogate"}, domain=self.domain())
        require_compatible_artifact(artifact, self.domain())
        with self.assertRaises(ValueError):
            require_compatible_artifact(artifact, self.domain("E5_value_gated_chain"))


if __name__ == "__main__":
    unittest.main()
