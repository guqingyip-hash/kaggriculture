"""Train a shadow neural surrogate from immutable Kaggriculture rollouts.

The model is intentionally offline: it reads JSONL evidence, writes model
artifacts, and never imports the competition ``main.py`` or changes the live
optimization controller.  It predicts terminal score, high-score probability,
and pairwise strategy order from a joint Macro + Execution feature vector.
"""

from __future__ import annotations

import argparse
from collections import defaultdict
from dataclasses import dataclass
import hashlib
import json
import math
from pathlib import Path
import random
import sys
from typing import Any, Iterable

import numpy as np
import torch
from torch import Tensor, nn
from torch.utils.data import DataLoader, TensorDataset


ROOT = Path(__file__).resolve().parents[1]
SUPPORTED_SCHEMAS = {"macro_v3_rollout_v1", "execution_v3_rollout_v1"}


@dataclass(frozen=True)
class Example:
    """One real rollout with only decision-time features and terminal labels."""

    group_id: str
    pair_context: str
    score: float
    values: dict[str, float | str]


def stable_hash(value: Any) -> str:
    payload = json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def flatten(prefix: str, value: Any, target: dict[str, float | str]) -> None:
    """Flatten nested genomes while retaining strings for later one-hot encoding."""
    if isinstance(value, dict):
        for key, nested in sorted(value.items()):
            flatten(f"{prefix}.{key}", nested, target)
    elif isinstance(value, bool):
        target[prefix] = float(value)
    elif isinstance(value, (int, float)) and math.isfinite(float(value)):
        target[prefix] = float(value)
    elif isinstance(value, str):
        target[prefix] = value


def row_to_example(row: dict[str, Any], source: Path) -> Example | None:
    """Convert one compatible zero-error rollout into a leak-safe example."""
    if row.get("label_schema") not in SUPPORTED_SCHEMAS:
        return None
    if int(row.get("agent_error_turns", 0)) != 0:
        return None
    macro = row.get("macro_genome", row.get("genome"))
    execution = row.get("execution_genome")
    if not isinstance(macro, dict) or not isinstance(execution, dict):
        return None
    try:
        score = float(row["final_score"])
    except (KeyError, TypeError, ValueError):
        return None
    if not math.isfinite(score):
        return None

    values: dict[str, float | str] = {}
    flatten("macro", macro, values)
    flatten("execution", execution, values)
    # These are observable evaluation conditions, not future outcome fields.
    values["context.opponent"] = str(row.get("opponent", "unknown"))
    values["context.seat"] = float(row.get("seat", -1))
    values["context.label_schema"] = str(row["label_schema"])

    macro_hash = stable_hash(macro)
    execution_hash = stable_hash(execution)
    group_id = f"{macro_hash}:{execution_hash}"
    # Candidate rows in one source/seed/seat context form meaningful ranking
    # comparisons: they face the same random draw and opponent placement.
    pair_context = ":".join((
        str(source.resolve()), str(row.get("opponent", "unknown")),
        str(row.get("seed", "unknown")), str(row.get("seat", "unknown")),
    ))
    return Example(group_id=group_id, pair_context=pair_context, score=score, values=values)


def read_examples(runs_root: Path, maximum_outer: int | None = None) -> tuple[list[Example], dict[str, int]]:
    examples: list[Example] = []
    stats = {"files": 0, "rows": 0, "accepted": 0, "rejected": 0, "live_files_skipped": 0}
    for path in sorted(runs_root.rglob("*_labels.jsonl")):
        # The optimization controller appends a line at a time.  Training on a
        # partially written outer round is both non-reproducible and risks a
        # malformed final JSON line, so consume only rounds with a joint audit.
        outer = next((parent for parent in path.parents if parent.name.startswith("outer_")), None)
        if outer is not None and maximum_outer is not None:
            try:
                if int(outer.name.removeprefix("outer_")) > maximum_outer:
                    stats["live_files_skipped"] += 1
                    continue
            except ValueError:
                raise ValueError(f"unexpected outer directory name: {outer.name}")
        if outer is not None and not (outer / "joint_audit" / "joint_audit_report.json").exists():
            stats["live_files_skipped"] += 1
            continue
        stats["files"] += 1
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if not line.strip():
                continue
            stats["rows"] += 1
            try:
                row = json.loads(line)
            except json.JSONDecodeError as error:
                raise ValueError(f"invalid JSON at {path}:{number}") from error
            item = row_to_example(row, path)
            if item is None:
                stats["rejected"] += 1
            else:
                examples.append(item)
                stats["accepted"] += 1
    if not examples:
        raise ValueError("no compatible zero-error macro/execution V3 labels found")
    return examples, stats


def partition(group_id: str) -> str:
    """Deterministic policy-combination split: no genome pair crosses splits."""
    bucket = int(stable_hash(group_id)[:8], 16) % 100
    if bucket < 70:
        return "train"
    if bucket < 85:
        return "validation"
    return "test"


@dataclass(frozen=True)
class FeatureSpec:
    numeric_names: tuple[str, ...]
    categorical_values: dict[str, tuple[str, ...]]
    mean: np.ndarray
    std: np.ndarray

    @property
    def names(self) -> tuple[str, ...]:
        encoded = [*self.numeric_names]
        for name, values in self.categorical_values.items():
            encoded.extend(f"{name}={value}" for value in values)
        return tuple(encoded)


def fit_feature_spec(examples: Iterable[Example]) -> FeatureSpec:
    rows = list(examples)
    numeric_names = sorted({key for row in rows for key, value in row.values.items() if isinstance(value, float)})
    categorical_names = sorted({key for row in rows for key, value in row.values.items() if isinstance(value, str)})
    categorical_values = {
        name: tuple(sorted({str(row.values.get(name, "<missing>")) for row in rows}))
        for name in categorical_names
    }
    raw = np.vstack([encode_raw(row, numeric_names, categorical_values) for row in rows])
    mean, std = raw.mean(axis=0), raw.std(axis=0)
    std[std < 1e-8] = 1.0
    return FeatureSpec(tuple(numeric_names), categorical_values, mean, std)


def encode_raw(
    example: Example,
    numeric_names: Iterable[str],
    categorical_values: dict[str, tuple[str, ...]],
) -> np.ndarray:
    values: list[float] = [float(example.values.get(name, 0.0)) for name in numeric_names]
    for name, vocabulary in categorical_values.items():
        current = str(example.values.get(name, "<missing>"))
        values.extend(1.0 if current == item else 0.0 for item in vocabulary)
    return np.asarray(values, dtype=np.float32)


def encode(example: Example, spec: FeatureSpec) -> np.ndarray:
    raw = encode_raw(example, spec.numeric_names, spec.categorical_values)
    return ((raw - spec.mean) / spec.std).astype(np.float32)


def make_pairs(examples: list[Example], maximum: int, seed: int) -> list[tuple[int, int, float]]:
    """Sample comparisons only among candidates facing the same seed/seat draw."""
    groups: dict[str, list[int]] = defaultdict(list)
    for index, row in enumerate(examples):
        groups[row.pair_context].append(index)
    pairs: list[tuple[int, int, float]] = []
    rng = random.Random(seed)
    for indexes in groups.values():
        if len(indexes) < 2:
            continue
        # Bounded random pairs avoid O(n^2) expansion for large populations.
        local_count = min(len(indexes) * 4, 128)
        for _ in range(local_count):
            left, right = rng.sample(indexes, 2)
            delta = examples[left].score - examples[right].score
            if delta:
                pairs.append((left, right, 1.0 if delta > 0 else 0.0))
    rng.shuffle(pairs)
    return pairs[:maximum]


class JointSurrogate(nn.Module):
    """Shared representation with score, quality, and relative-ranking heads."""

    def __init__(self, feature_count: int) -> None:
        super().__init__()
        self.trunk = nn.Sequential(
            nn.Linear(feature_count, 256), nn.LayerNorm(256), nn.ReLU(), nn.Dropout(0.10),
            nn.Linear(256, 128), nn.ReLU(), nn.Dropout(0.05),
            nn.Linear(128, 64), nn.ReLU(),
        )
        self.score_head = nn.Linear(64, 1)
        self.quality_head = nn.Linear(64, 1)
        self.rank_head = nn.Linear(64, 1)

    def forward(self, inputs: Tensor) -> tuple[Tensor, Tensor, Tensor]:
        latent = self.trunk(inputs)
        return self.score_head(latent).squeeze(-1), self.quality_head(latent).squeeze(-1), self.rank_head(latent).squeeze(-1)


def rank(values: np.ndarray) -> np.ndarray:
    """Ordinal ranks for a dependency-free Spearman correlation."""
    order = np.argsort(values, kind="stable")
    result = np.empty(len(values), dtype=np.float64)
    result[order] = np.arange(len(values), dtype=np.float64)
    return result


def evaluate(
    model: JointSurrogate, features: np.ndarray, scores: np.ndarray, quality: np.ndarray,
    score_mean: float, score_std: float, pairs: list[tuple[int, int, float]], device: torch.device,
) -> dict[str, float]:
    model.eval()
    with torch.no_grad():
        tensor = torch.from_numpy(features).to(device)
        score_z, quality_logit, rank_score = model(tensor)
        prediction = score_z.cpu().numpy() * score_std + score_mean
        quality_pred = (torch.sigmoid(quality_logit).cpu().numpy() >= 0.5).astype(np.float32)
        ranking = rank_score.cpu().numpy()
    mae = float(np.abs(prediction - scores).mean())
    correlation = float(np.corrcoef(rank(prediction), rank(scores))[0, 1]) if len(scores) > 1 else 0.0
    quality_accuracy = float((quality_pred == quality).mean())
    if pairs:
        correct = [(ranking[left] > ranking[right]) == bool(target) for left, right, target in pairs]
        pair_accuracy = float(np.mean(correct))
    else:
        pair_accuracy = 0.0
    return {"mae": mae, "spearman": correlation, "quality_accuracy": quality_accuracy, "pair_accuracy": pair_accuracy}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("runs_root", type=Path)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--epochs", type=int, default=40)
    parser.add_argument("--batch-size", type=int, default=512)
    parser.add_argument("--max-pairs", type=int, default=60000)
    parser.add_argument("--maximum-outer", type=int, default=None,
                        help="freeze training to completed outer_NNN directories through this number")
    parser.add_argument("--seed", type=int, default=20260905)
    parser.add_argument("--device", choices=("auto", "cpu", "cuda"), default="auto")
    args = parser.parse_args()
    if args.epochs < 1 or args.batch_size < 1:
        parser.error("epochs and batch size must be positive")
    random.seed(args.seed); np.random.seed(args.seed); torch.manual_seed(args.seed)
    if args.device == "cuda" and not torch.cuda.is_available():
        raise RuntimeError("CUDA was requested but this PyTorch build has no usable CUDA device")
    device = torch.device("cuda" if args.device == "auto" and torch.cuda.is_available() else args.device if args.device != "auto" else "cpu")

    examples, read_stats = read_examples(args.runs_root, args.maximum_outer)
    split = {name: [item for item in examples if partition(item.group_id) == name] for name in ("train", "validation", "test")}
    if min(len(rows) for rows in split.values()) < 20:
        raise RuntimeError("one policy-group split has too few examples; refusing an uninformative training run")
    spec = fit_feature_spec(split["train"])
    arrays = {name: np.vstack([encode(item, spec) for item in rows]) for name, rows in split.items()}
    scores = {name: np.asarray([item.score for item in rows], dtype=np.float32) for name, rows in split.items()}
    score_mean, score_std = float(scores["train"].mean()), float(scores["train"].std())
    if score_std < 1e-8:
        raise RuntimeError("training labels have no score variance")
    threshold = float(np.quantile(scores["train"], 0.75))
    quality = {name: (scores[name] >= threshold).astype(np.float32) for name in split}
    pairs = {name: make_pairs(split[name], args.max_pairs, args.seed + index) for index, name in enumerate(split)}

    model = JointSurrogate(arrays["train"].shape[1]).to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=1e-3, weight_decay=1e-4)
    score_loss = nn.HuberLoss(delta=1.0)
    class_loss = nn.BCEWithLogitsLoss()
    train_data = TensorDataset(
        torch.from_numpy(arrays["train"]),
        torch.from_numpy((scores["train"] - score_mean) / score_std),
        torch.from_numpy(quality["train"]),
    )
    loader = DataLoader(train_data, batch_size=args.batch_size, shuffle=True)
    pair_rng = random.Random(args.seed)
    history: list[dict[str, float | int]] = []
    best_state: dict[str, Tensor] | None = None
    best_validation = float("inf")

    for epoch in range(1, args.epochs + 1):
        model.train()
        losses: list[float] = []
        for x, y_score, y_quality in loader:
            x, y_score, y_quality = x.to(device), y_score.to(device), y_quality.to(device)
            prediction, quality_logit, _ = model(x)
            loss = score_loss(prediction, y_score) + 0.25 * class_loss(quality_logit, y_quality)
            optimizer.zero_grad(); loss.backward(); optimizer.step()
            losses.append(float(loss.detach().cpu()))
        if pairs["train"]:
            sampled = pair_rng.sample(pairs["train"], min(args.batch_size, len(pairs["train"])))
            left = torch.from_numpy(arrays["train"][[pair[0] for pair in sampled]]).to(device)
            right = torch.from_numpy(arrays["train"][[pair[1] for pair in sampled]]).to(device)
            target = torch.tensor([pair[2] for pair in sampled], dtype=torch.float32, device=device)
            _, _, rank_left = model(left); _, _, rank_right = model(right)
            loss = 0.25 * class_loss(rank_left - rank_right, target)
            optimizer.zero_grad(); loss.backward(); optimizer.step()
            losses.append(float(loss.detach().cpu()))
        validation = evaluate(model, arrays["validation"], scores["validation"], quality["validation"], score_mean, score_std, pairs["validation"], device)
        history.append({"epoch": epoch, "train_loss": float(np.mean(losses)), **{f"validation_{key}": value for key, value in validation.items()}})
        if validation["mae"] < best_validation:
            best_validation = validation["mae"]
            best_state = {key: value.detach().cpu().clone() for key, value in model.state_dict().items()}

    assert best_state is not None
    model.load_state_dict(best_state)
    report = {
        "schema": "joint_neural_surrogate_v1_report",
        "device": str(device), "torch_version": torch.__version__, "seed": args.seed,
        "maximum_outer": args.maximum_outer,
        "read_stats": read_stats,
        "split_examples": {name: len(rows) for name, rows in split.items()},
        "split_unique_policy_pairs": {name: len({row.group_id for row in rows}) for name, rows in split.items()},
        "feature_count": len(spec.names), "feature_names": list(spec.names),
        "score_mean": score_mean, "score_std": score_std, "high_score_threshold": threshold,
        "pair_counts": {name: len(value) for name, value in pairs.items()},
        "best_validation_mae": best_validation,
        "validation": evaluate(model, arrays["validation"], scores["validation"], quality["validation"], score_mean, score_std, pairs["validation"], device),
        "heldout_test": evaluate(model, arrays["test"], scores["test"], quality["test"], score_mean, score_std, pairs["test"], device),
        "history": history,
        "safety_note": "shadow model only; no EA selection or competition-agent action is changed by this run",
    }
    args.output_dir.mkdir(parents=True, exist_ok=True)
    torch.save({"schema": "joint_neural_surrogate_v1", "state_dict": model.state_dict(), "feature_names": spec.names,
                "numeric_names": spec.numeric_names, "categorical_values": spec.categorical_values,
                "feature_mean": spec.mean, "feature_std": spec.std, "score_mean": score_mean, "score_std": score_std,
                "high_score_threshold": threshold}, args.output_dir / "model.pt")
    (args.output_dir / "report.json").write_text(json.dumps(report, indent=2, allow_nan=False), encoding="utf-8")
    (args.output_dir / "split_manifest.json").write_text(json.dumps({
        "schema": "joint_neural_surrogate_v1_split", "rule": "hash(macro_genome, execution_genome)",
        "counts": {name: len(rows) for name, rows in split.items()},
        "unique_policy_pairs": {name: len({row.group_id for row in rows}) for name, rows in split.items()},
    }, indent=2), encoding="utf-8")
    print(json.dumps({"output": str(args.output_dir.resolve()), "device": str(device), "heldout_test": report["heldout_test"]}, allow_nan=False))


if __name__ == "__main__":
    main()
