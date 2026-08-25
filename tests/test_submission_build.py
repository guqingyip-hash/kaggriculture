"""Tests for reproducible, self-describing submission archives."""

import sys
import tarfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from scripts.build_submission import (
    MANIFEST_NAME,
    archive_members,
    build_submission,
    read_manifest,
    scratch_directory,
    smoke_submission,
    verify_submission,
)


class SubmissionBuildTests(unittest.TestCase):
    def test_archive_has_v5_manifest_hashes_and_no_local_paths(self):
        with scratch_directory("test-build-") as temp:
            output = temp / "submission.tar.gz"
            build_submission(PROJECT_ROOT / "main.py", output)
            members = archive_members(output)
            self.assertEqual(members[0], "main.py")
            self.assertIn("farm_agent/controller.py", members)
            self.assertIn(MANIFEST_NAME, members)
            self.assertTrue(output.with_name(output.name + ".sha256").is_file())
            self.assertFalse(any(str(PROJECT_ROOT) in member for member in members))

            manifest = verify_submission(output)
            self.assertEqual(manifest["policy_name"], "K009_OPTIMIZATION_V5")
            self.assertEqual(
                manifest["environment"]["kaggle_environments"], "1.32.7"
            )
            self.assertIn("main.py", manifest["files"])

            with tarfile.open(output, "r:gz") as archive:
                source = archive.extractfile("main.py").read().decode("utf-8")
            self.assertNotIn(str(PROJECT_ROOT), source)
            self.assertIn('POLICY_NAME = "K009_OPTIMIZATION_V5"', source)

    def test_isolated_archive_executes_contract(self):
        with scratch_directory("test-smoke-") as temp:
            output = temp / "submission.tar.gz"
            build_submission(PROJECT_ROOT / "main.py", output)
            smoke = smoke_submission(output)
            self.assertEqual(smoke["policy"], "K009_OPTIMIZATION_V5")
            self.assertLessEqual(len(smoke["action"]["market"]), 10)

    def test_manifest_can_be_read_without_extracting(self):
        with scratch_directory("test-manifest-") as temp:
            output = temp / "submission.tar.gz"
            build_submission(PROJECT_ROOT / "main.py", output)
            self.assertEqual(read_manifest(output)["competition"], "kaggriculture")


if __name__ == "__main__":
    unittest.main()
