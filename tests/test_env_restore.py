"""Pin the environment restore capability that counterfactual labels rely on.

Gate 1 verified that kaggriculture is fully stateless: restoring an env from
`steps[:k+1]` plus `info={"seed": seed}` reproduces the continuation
bit-for-bit under matched actions. If a future kaggle-environments upgrade
breaks this, counterfactual dataset labeling (Gate 2) must be re-audited.
"""

import json
import unittest

from kaggle_environments import make

EPISODE_STEPS = 48
FORK_STEP = 24  # hour 0 of day 1


def _recorded_episode(seed=1234):
    env = make(
        "kaggriculture",
        configuration={"episodeSteps": EPISODE_STEPS, "seed": seed},
    )
    env.run(["random", "random"])
    return env


def _pure_steps(env, count):
    return json.loads(json.dumps(env.steps[:count]))


class EnvRestoreTests(unittest.TestCase):
    def test_restore_reproduces_tail_bit_for_bit(self):
        env = _recorded_episode()
        seed = env.info["seed"]
        restored = make(
            "kaggriculture",
            configuration={"episodeSteps": EPISODE_STEPS},
            info={"seed": seed},
            steps=_pure_steps(env, FORK_STEP + 1),
        )
        for index in range(FORK_STEP + 1, len(env.steps)):
            restored.step([
                env.steps[index][0]["action"],
                env.steps[index][1]["action"],
            ])
        self.assertEqual(
            _pure_steps(env, len(env.steps))[FORK_STEP + 1:],
            _pure_steps(restored, len(restored.steps))[FORK_STEP + 1:],
        )

    def test_restore_survives_replay_json_round_trip(self):
        env = _recorded_episode()
        replay = env.toJSON()
        restored = make(
            "kaggriculture",
            configuration=replay["configuration"],
            info={"seed": replay["info"]["seed"]},
            steps=replay["steps"][: FORK_STEP + 1],
        )
        for index in range(FORK_STEP + 1, len(env.steps)):
            restored.step([
                env.steps[index][0]["action"],
                env.steps[index][1]["action"],
            ])
        final_original = env.steps[-1][0]["observation"]["farms"]
        final_restored = restored.steps[-1][0]["observation"]["farms"]
        self.assertEqual(
            json.loads(json.dumps(final_original)),
            json.loads(json.dumps(final_restored)),
        )


if __name__ == "__main__":
    unittest.main()
