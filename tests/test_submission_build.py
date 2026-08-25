"""Tests for the reproducible multi-file Kaggriculture archive."""

import sys
import tarfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from scripts.build_submission import archive_members, build_submission


class SubmissionBuildTests(unittest.TestCase):
    def test_archive_has_root_main_and_package_without_local_paths(self):
        agent = PROJECT_ROOT / "experiment_agents" / "ga_extended_smoke_7001.py"
        output = PROJECT_ROOT / ".tmp" / "test_submission.tar.gz"
        output.parent.mkdir(exist_ok=True)
        build_submission(agent, output)
        members = archive_members(output)
        self.assertEqual(members[0], "main.py")
        self.assertIn("farm_agent/controller.py", members)
        self.assertIn("farm_agent/models.py", members)
        self.assertFalse(any(str(PROJECT_ROOT) in member for member in members))
        with tarfile.open(output, "r:gz") as archive:
            source = archive.extractfile("main.py").read().decode("utf-8")
        self.assertNotIn(str(PROJECT_ROOT), source)
        self.assertIn("def agent(obs):", source)


if __name__ == "__main__":
    unittest.main()
