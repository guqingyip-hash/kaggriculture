"""Replay archive: store full episodes as restorable, hashed artifacts.

Gate 1 proved kaggriculture is stateless: a replay JSON (`env.toJSON()`)
contains everything needed to restore any decision point bit-for-bit
(`steps` + `info.seed`). Archiving one gzip per episode therefore archives
the ability to re-analyze the episode later without re-simulating it.

Storage layout:

```text
runs/replays/<name>__seed<SEED>__seat<SEAT>.json.gz   # one per episode
runs/replays/manifest.jsonl                            # one line per episode
```

Each manifest line carries provenance: agent, opponent, seed, seat,
environment version, final scores, SHA-256 of the payload, and byte size.
"""

import argparse
import gzip
import hashlib
import importlib.metadata
import json
import sys
from datetime import datetime
from pathlib import Path

from kaggle_environments import make

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

REPLAY_DIR = PROJECT_ROOT / "runs" / "replays"


def save_replay(
    env,
    *,
    directory: Path = REPLAY_DIR,
    name: str,
    seed: int,
    seat: int,
    opponent: str,
    agent: str,
) -> Path:
    """Serialize a finished episode to a gzipped replay plus manifest line."""
    payload = {
        "metadata": {
            "created_at": datetime.now().astimezone().isoformat(
                timespec="seconds"),
            "environment_version": importlib.metadata.version(
                "kaggle-environments"),
            "name": name,
            "seed": seed,
            "seat": seat,
            "opponent": opponent,
            "agent": agent,
            "final_scores": [
                float(step.reward or 0.0) for step in env.steps[-1]
            ],
        },
        "replay": env.toJSON(),
    }
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{name}__seed{seed}__seat{seat}.json.gz"
    blob = json.dumps(payload, sort_keys=True).encode("utf-8")
    path.write_bytes(gzip.compress(blob))
    manifest_line = {
        **payload["metadata"],
        "file": path.name,
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "bytes": path.stat().st_size,
    }
    with (directory / "manifest.jsonl").open("a", encoding="utf-8",
                                            newline="\n") as handle:
        handle.write(json.dumps(manifest_line, sort_keys=True) + "\n")
    return path


def load_replay(path: Path) -> dict:
    """Read a gzipped replay archive back into the payload dict."""
    return json.loads(gzip.decompress(path.read_bytes()).decode("utf-8"))


def restore_from_replay(payload: dict, upto_step: int | None = None):
    """Rebuild an env at the replay's end (or at step `upto_step`).

    The episode seed is recovered from `info`, which the framework persists
    even for unseeded episodes. Matched randomness therefore holds for
    continuations.
    """
    replay = payload["replay"]
    steps = replay["steps"]
    if upto_step is not None:
        steps = steps[: upto_step + 1]
    configuration = dict(replay["configuration"])
    configuration.pop("seed", None)
    return make(
        "kaggriculture",
        configuration=configuration,
        info={"seed": replay["info"]["seed"]},
        steps=json.loads(json.dumps(steps)),
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run one episode and archive its replay.")
    parser.add_argument("--agent", default="main.py")
    parser.add_argument("--opponent", default="starter")
    parser.add_argument("--seed", type=int, default=28000)
    parser.add_argument("--seat", type=int, default=0)
    parser.add_argument("--name", default=None)
    args = parser.parse_args()

    env = make(
        "kaggriculture",
        configuration={"episodeSteps": 720, "seed": args.seed},
        debug=False,
    )
    agents = ([args.agent, args.opponent] if args.seat == 0
              else [args.opponent, args.agent])
    env.run(agents)
    path = save_replay(
        env,
        name=args.name or Path(args.agent).stem,
        seed=args.seed,
        seat=args.seat,
        opponent=args.opponent,
        agent=args.agent,
    )
    scores = [float(step.reward or 0.0) for step in env.steps[-1]]
    print(f"scores={scores} archived={path}")


if __name__ == "__main__":
    main()
