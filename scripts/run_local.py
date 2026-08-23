"""Run the local Kaggriculture agent against an official built-in opponent."""

from pathlib import Path
import json

from kaggle_environments import make


PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPLAY_DIR = PROJECT_ROOT / "replays"


def main() -> None:
    REPLAY_DIR.mkdir(exist_ok=True)

    env = make(
        "kaggriculture",
        configuration={"episodeSteps": 720},
        debug=True,
    )
    env.run([str(PROJECT_ROOT / "main.py"), "random"])

    final_step = env.steps[-1]
    result = [
        {
            "player": index,
            "reward": state.reward,
            "status": state.status,
        }
        for index, state in enumerate(final_step)
    ]
    print(result)

    replay_path = REPLAY_DIR / "first_local_replay.json"
    replay_path.write_text(
        json.dumps(env.toJSON()),
        encoding="utf-8",
    )
    print(f"Replay saved to: {replay_path}")


if __name__ == "__main__":
    main()
