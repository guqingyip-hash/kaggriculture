"""Build, verify, and smoke-test a reproducible Kaggriculture archive."""

import argparse
from contextlib import contextmanager
import gzip
import hashlib
import importlib.metadata
import io
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import uuid
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_AGENT = PROJECT_ROOT / "main.py"
DEFAULT_OUTPUT = PROJECT_ROOT / "dist" / "submission_k009_optimization_v5.tar.gz"
MANIFEST_NAME = "submission_manifest.json"


@contextmanager
def scratch_directory(prefix: str):
    """Create a private ignored directory without Windows tempfile ACLs."""
    root = PROJECT_ROOT / ".tmp"
    root.mkdir(exist_ok=True)
    target = root / f"{prefix}{uuid.uuid4().hex}"
    target.mkdir()
    try:
        yield target
    finally:
        shutil.rmtree(target, ignore_errors=True)


def sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _git_value(*args: str) -> str:
    result = subprocess.run(
        ["git", *args],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    return result.stdout.strip() if result.returncode == 0 else "unknown"


def _policy_name(source: str, fallback: str) -> str:
    match = re.search(
        r"^POLICY_NAME\s*=\s*[\"']([^\"']+)[\"']\s*$",
        source,
        flags=re.MULTILINE,
    )
    return match.group(1) if match else fallback.upper()


def _environment_version() -> str:
    try:
        return importlib.metadata.version("kaggle-environments")
    except importlib.metadata.PackageNotFoundError:
        return "not-installed"


def _tar_info(name: str, payload: bytes) -> tarfile.TarInfo:
    info = tarfile.TarInfo(name)
    info.size = len(payload)
    info.mtime = 0
    info.mode = 0o644
    info.uid = info.gid = 0
    info.uname = info.gname = ""
    return info


def _source_files(agent_path: Path) -> dict[str, bytes]:
    files = {"main.py": agent_path.read_bytes()}
    for source in sorted((PROJECT_ROOT / "farm_agent").glob("*.py")):
        files[f"farm_agent/{source.name}"] = source.read_bytes()
    return files


def build_submission(agent_path: Path, output_path: Path) -> Path:
    """Build an archive and a sibling SHA256 file."""
    agent_path = agent_path.resolve()
    if not agent_path.is_file() or PROJECT_ROOT not in agent_path.parents:
        raise ValueError("agent_path must be a Python file inside the project")
    if agent_path.suffix != ".py":
        raise ValueError("agent_path must be a Python file")

    files = _source_files(agent_path)
    root_source = files["main.py"].decode("utf-8")
    manifest = {
        "schema_version": 1,
        "competition": "kaggriculture",
        "policy_name": _policy_name(root_source, agent_path.stem),
        "source_agent": agent_path.relative_to(PROJECT_ROOT).as_posix(),
        "git_commit": _git_value("rev-parse", "HEAD"),
        "git_dirty": bool(_git_value("status", "--porcelain")),
        "environment": {
            "python": platform.python_version(),
            "kaggle_environments": _environment_version(),
        },
        "files": {name: sha256_bytes(payload) for name, payload in files.items()},
    }
    manifest_payload = (
        json.dumps(manifest, indent=2, sort_keys=True, ensure_ascii=True).encode("utf-8")
        + b"\n"
    )

    output_path = output_path.resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("wb") as raw:
        with gzip.GzipFile(fileobj=raw, mode="wb", mtime=0) as compressed:
            with tarfile.open(
                fileobj=compressed, mode="w", format=tarfile.PAX_FORMAT
            ) as archive:
                for name, payload in files.items():
                    archive.addfile(_tar_info(name, payload), io.BytesIO(payload))
                archive.addfile(
                    _tar_info(MANIFEST_NAME, manifest_payload),
                    io.BytesIO(manifest_payload),
                )

    digest = sha256_file(output_path)
    output_path.with_name(output_path.name + ".sha256").write_text(
        f"{digest}  {output_path.name}\n", encoding="ascii"
    )
    return output_path


def archive_members(path: Path) -> list[str]:
    with tarfile.open(path, "r:gz") as archive:
        return archive.getnames()


def read_manifest(path: Path) -> dict[str, object]:
    with tarfile.open(path, "r:gz") as archive:
        member = archive.extractfile(MANIFEST_NAME)
        if member is None:
            raise ValueError("archive does not contain submission_manifest.json")
        return json.loads(member.read().decode("utf-8"))


def verify_submission(path: Path) -> dict[str, object]:
    """Validate archive paths, manifest hashes, and sibling archive hash."""
    path = path.resolve()
    manifest = read_manifest(path)
    expected = manifest.get("files")
    if not isinstance(expected, dict):
        raise ValueError("manifest files field is invalid")
    with tarfile.open(path, "r:gz") as archive:
        for name in archive.getnames():
            member_path = Path(name)
            if member_path.is_absolute() or ".." in member_path.parts or "\\" in name:
                raise ValueError(f"unsafe archive member: {name}")
        for name, expected_digest in expected.items():
            member = archive.extractfile(str(name))
            if member is None:
                raise ValueError(f"manifest member is missing: {name}")
            if sha256_bytes(member.read()) != expected_digest:
                raise ValueError(f"hash mismatch for {name}")

    sidecar = path.with_name(path.name + ".sha256")
    if not sidecar.is_file():
        raise ValueError("archive SHA256 sidecar is missing")
    recorded = sidecar.read_text(encoding="ascii").split()[0]
    if recorded != sha256_file(path):
        raise ValueError("archive SHA256 sidecar does not match")
    return manifest


def smoke_submission(path: Path) -> dict[str, object]:
    """Extract in isolation, import main, and execute one observation."""
    verify_submission(path)
    with scratch_directory("kaggriculture-submission-") as target:
        with tarfile.open(path, "r:gz") as archive:
            archive.extractall(target, filter="data")
        code = r'''
import json
import main

tiles = [[None if x < 5 and y < 5 else "LOCKED" for x in range(10)] for y in range(10)]
farm = {
    "money": 3000.0,
    "farmer": [4, 4],
    "hands": [],
    "tiles": tiles,
    "hires_today": 0,
    "unlocked_quadrants": ["NW"],
}
obs = {
    "player": 0,
    "step": 0,
    "day": 0,
    "hour": 0,
    "farms": [farm, {**farm, "farmer": [5, 5]}],
    "private": {"shed": {}, "seeds": {}, "inventories": [{}]},
    "market": {"prices": {}, "inventory": {}},
    "town": {"unlocked_shops": []},
}
action = main.agent(obs)
assert set(action) == {"farmer", "hands", "market"}
assert isinstance(action["farmer"], list)
assert action["hands"] == []
assert len(action["market"]) <= 10
print(json.dumps({"policy": main.POLICY_NAME, "action": action}, sort_keys=True))
'''
        environment = os.environ.copy()
        environment.pop("PYTHONPATH", None)
        environment["PYTHONNOUSERSITE"] = "1"
        result = subprocess.run(
            [sys.executable, "-c", code],
            cwd=target,
            env=environment,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        if result.returncode != 0:
            raise RuntimeError(
                "isolated archive smoke test failed:\n" + result.stdout + result.stderr
            )
        return json.loads(result.stdout.strip().splitlines()[-1])


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--agent", type=Path, default=DEFAULT_AGENT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()

    output = build_submission(args.agent, args.output)
    manifest = verify_submission(output)
    smoke = smoke_submission(output)
    print(f"Built and verified: {output}")
    print(f"Policy: {manifest['policy_name']}")
    print(f"SHA256: {sha256_file(output)}")
    print(f"Isolated smoke: {smoke['policy']}")
    print(f"Size: {output.stat().st_size / (1024 * 1024):.3f} MiB")


if __name__ == "__main__":
    main()
