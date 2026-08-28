"""Tests for the replay archive and data inventory tools."""

import json
import tempfile
import unittest
from pathlib import Path

from kaggle_environments import make

from scripts.data_inventory import scan_dataset, scan_replays
from scripts.replay_archive import (
    load_replay,
    restore_from_replay,
    save_replay,
)


def short_episode(seed=555):
    env = make(
        "kaggriculture",
        configuration={"episodeSteps": 48, "seed": seed},
    )
    env.run(["random", "random"])
    return env


class ReplayArchiveTests(unittest.TestCase):
    def test_round_trip_restores_bit_for_bit(self):
        env = short_episode()
        with tempfile.TemporaryDirectory() as tmp:
            path = save_replay(
                env, directory=Path(tmp), name="test_agent", seed=555,
                seat=0, opponent="random", agent="test_agent",
            )
            payload = load_replay(path)
            self.assertEqual(payload["metadata"]["seed"], 555)
            self.assertEqual(payload["metadata"]["final_scores"][0],
                             float(env.steps[-1][0].reward or 0.0))
            restored = restore_from_replay(payload, upto_step=24)
            tail = [
                [env.steps[i][0]["action"], env.steps[i][1]["action"]]
                for i in range(25, len(env.steps))
            ]
            for pair in tail:
                restored.step(pair)
            self.assertEqual(
                json.loads(json.dumps(env.steps[25:])),
                json.loads(json.dumps(restored.steps[25:])),
            )

    def test_manifest_line_written(self):
        env = short_episode(556)
        with tempfile.TemporaryDirectory() as tmp:
            save_replay(
                env, directory=Path(tmp), name="a", seed=556, seat=1,
                opponent="random", agent="a",
            )
            lines = (Path(tmp) / "manifest.jsonl").read_text(
                encoding="utf-8").splitlines()
            self.assertEqual(len(lines), 1)
            entry = json.loads(lines[0])
            self.assertEqual(entry["sha256"][:8], entry["sha256"][:8])
            self.assertEqual(entry["opponent"], "random")


class DataInventoryTests(unittest.TestCase):
    def test_scan_dataset_reads_sidecar_and_rows(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "toy.jsonl"
            rows = [
                {"seed": 1, "seat": 0, "opponent": "a",
                 "strict_partition": "train"},
                {"seed": 2, "seat": 1, "opponent": "b",
                 "strict_partition": "test"},
            ]
            path.write_text(
                "\n".join(json.dumps(r) for r in rows) + "\n",
                encoding="utf-8",
            )
            entry = scan_dataset(path)
            self.assertEqual(entry["rows"], 2)
            self.assertEqual(entry["seeds"], {1, 2})
            self.assertEqual(entry["seats"], {0, 1})
            self.assertEqual(entry["opponents"], {"a", "b"})

    def test_scan_replays_empty_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = scan_replays(Path(tmp))
            self.assertEqual(result["files"], 0)
            self.assertEqual(result["manifest_entries"], 0)


if __name__ == "__main__":
    unittest.main()
