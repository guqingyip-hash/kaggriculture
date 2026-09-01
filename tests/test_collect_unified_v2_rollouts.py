"""Evidence-file integrity guards for resumable rollout collection."""

import json
from pathlib import Path
import tempfile
import unittest

from scripts.collect_unified_v2_rollouts import completed


class CollectorIntegrityTests(unittest.TestCase):
    def test_completed_rejects_duplicate_episode_ids(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "labels.jsonl"
            row = json.dumps({"episode_id": "same"})
            path.write_text(row + "\n" + row + "\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "duplicate"):
                completed(path)

    def test_completed_rejects_truncated_json_line(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "labels.jsonl"
            path.write_text('{"episode_id":"ok"}\n{"episode_id":', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "invalid label row"):
                completed(path)


if __name__ == "__main__":
    unittest.main()
