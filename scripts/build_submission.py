"""Build a deterministic multi-file Kaggriculture submission archive."""

import argparse
import tarfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def build_submission(agent_path: Path, output_path: Path) -> Path:
    agent_path = agent_path.resolve()
    if not agent_path.is_file() or PROJECT_ROOT not in agent_path.parents:
        raise ValueError("agent_path must be a Python file inside the project")
    if agent_path.suffix != ".py":
        raise ValueError("agent_path must be a Python file")

    output_path = output_path.resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with tarfile.open(output_path, "w:gz", format=tarfile.PAX_FORMAT) as archive:
        archive.add(agent_path, arcname="main.py")
        for source in sorted((PROJECT_ROOT / "farm_agent").glob("*.py")):
            archive.add(source, arcname=f"farm_agent/{source.name}")
    return output_path


def archive_members(path: Path) -> list[str]:
    with tarfile.open(path, "r:gz") as archive:
        return archive.getnames()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--agent",
        type=Path,
        default=PROJECT_ROOT / "experiment_agents" / "ga_extended_smoke_7001.py",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=PROJECT_ROOT / "dist" / "submission_extended_7001.tar.gz",
    )
    args = parser.parse_args()
    output = build_submission(args.agent, args.output)
    members = archive_members(output)
    size_mib = output.stat().st_size / (1024 * 1024)
    print(f"Built: {output}")
    print(f"Size: {size_mib:.3f} MiB")
    print("Members:")
    for member in members:
        print(f"  {member}")


if __name__ == "__main__":
    main()
