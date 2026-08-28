"""Gate 4: small PyTorch residual ranker for candidate plans.

MUST run in the separate `kaggriculture-ml` Conda environment, never in the
project `.venv`. The model learns the residual between the counterfactual
commit return and the analytical total_score, so the blend
`total_score + residual` is the natural ranking rule and the analytical
selector remains the fallback.

Grouped by strict_partition (seed/opponent/Town hashed axes); no future
information is used (features come only from the decision-time state and
candidate heuristic scores — see docs/DATASET_LABEL_AUDIT.md).
"""

import argparse
import hashlib
import json
import sys
import time
from collections import defaultdict
from datetime import datetime
from pathlib import Path

import numpy as np
import torch

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.analyze_selector_baselines import (  # noqa: E402
    collect_feature_names,
    decision_key,
    evaluate_selector,
    feature_vector,
    fit_ridge,
    predict_ridge,
)


def load_rows(paths: list[Path]) -> list[dict]:
    rows = []
    for path in paths:
        rows.extend(
            json.loads(line)
            for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        )
    if not rows:
        raise SystemExit("no rows loaded")
    return rows


def residual_target(row: dict) -> float:
    return (
        row["counterfactual_return_from_state"]
        - row["candidate"]["total_score"]
    )


class ResidualMLP(torch.nn.Module):
    def __init__(self, input_dim: int, hidden=(64, 32)):
        super().__init__()
        layers = []
        prev = input_dim
        for width in hidden:
            layers += [torch.nn.Linear(prev, width), torch.nn.ReLU()]
            prev = width
        layers.append(torch.nn.Linear(prev, 1))
        self.net = torch.nn.Sequential(*layers)

    def forward(self, x):
        return self.net(x).squeeze(-1)


def pairwise_ranking_accuracy(groups) -> callable:
    """Return fn(pred_fn) -> pairwise concordance within decision points."""

    def score(pred_fn) -> float:
        correct = total = 0
        for rows in groups.values():
            for i in range(len(rows)):
                for j in range(i + 1, len(rows)):
                    actual = (
                        rows[i]["counterfactual_return_from_state"]
                        - rows[j]["counterfactual_return_from_state"]
                    )
                    predicted = pred_fn(rows[i]) - pred_fn(rows[j])
                    if actual == 0:
                        continue
                    total += 1
                    correct += 1 if actual * predicted > 0 else 0
        return correct / total if total else float("nan")

    return score


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("datasets", nargs="+", type=Path)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--epochs", type=int, default=200)
    parser.add_argument("--lr", type=float, default=1e-3)
    parser.add_argument("--hidden", type=str, default="64,32")
    parser.add_argument("--seed", type=int, default=123)
    parser.add_argument("--ridge-lambda", type=float, default=1.0)
    args = parser.parse_args()

    torch.manual_seed(args.seed)
    np.random.seed(args.seed)
    torch.set_num_threads(1)

    rows = load_rows(args.datasets)
    groups: dict[tuple, list[dict]] = defaultdict(list)
    for row in rows:
        groups[decision_key(row)].append(row)

    feature_names = collect_feature_names(rows)
    train = [r for r in rows if r["strict_partition"] == "train"]
    if not train:
        raise SystemExit("no strict-train rows; cannot train honestly")
    partitions = sorted({r["strict_partition"] for r in rows})

    X = np.array([feature_vector(r, feature_names) for r in train])
    y = np.array([residual_target(r) for r in train])
    mean = X.mean(axis=0)
    std = X.std(axis=0)
    std[std == 0.0] = 1.0

    hidden = tuple(int(w) for w in args.hidden.split(","))
    model = ResidualMLP(X.shape[1], hidden)
    optimizer = torch.optim.Adam(model.parameters(), lr=args.lr)
    loss_fn = torch.nn.MSELoss()
    y_mean = float(y.mean())
    y_std = float(y.std()) or 1.0
    Xt = torch.tensor((X - mean) / std, dtype=torch.float32)
    yt = torch.tensor((y - y_mean) / y_std, dtype=torch.float32)
    for epoch in range(args.epochs):
        optimizer.zero_grad()
        loss = loss_fn(model(Xt), yt)
        loss.backward()
        optimizer.step()

    def predict(row) -> float:
        x = torch.tensor(
            (np.array(feature_vector(row, feature_names)) - mean) / std,
            dtype=torch.float32,
        )
        with torch.no_grad():
            return float(model(x)) * y_std + y_mean

    def blended_return(row) -> float:
        return row["candidate"]["total_score"] + predict(row)

    # CPU inference timing on every row (batch size 1, as in competition).
    started = time.perf_counter()
    for row in rows:
        predict(row)
    inference_ms = (time.perf_counter() - started) / len(rows) * 1000

    ridge = fit_ridge(train, feature_names, args.ridge_lambda)

    def pick_current(candidates):
        return max(candidates, key=lambda r: r["candidate"]["total_score"])

    def pick_ridge(candidates):
        return max(
            candidates,
            key=lambda r: predict_ridge(ridge, r, feature_names),
        )

    def pick_mlp(candidates):
        return max(candidates, key=blended_return)

    def pick_oracle(candidates):
        return max(
            candidates, key=lambda r: r["counterfactual_return_from_state"]
        )

    selectors = {
        "oracle_upper_bound": pick_oracle,
        "current_total_score": pick_current,
        "ridge_ranker": pick_ridge,
        "residual_mlp_blend": pick_mlp,
    }
    rank_accuracy = pairwise_ranking_accuracy(groups)

    report = {
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "rows": len(rows),
        "decision_points": len(groups),
        "feature_count": len(feature_names),
        "train_rows": len(train),
        "final_train_mse": float(loss.item()),
        "final_train_mse_units": "standardized target (residual / target_std)",
        "cpu_inference_ms_per_row": inference_ms,
        "pairwise_ranking_accuracy": {
            "current_total_score": rank_accuracy(
                lambda r: r["candidate"]["total_score"]
            ),
            "residual_mlp_blend": rank_accuracy(blended_return),
        },
        "partitions": {},
    }
    for partition in partitions:
        part_groups = {
            key: [r for r in group if r["strict_partition"] == partition]
            for key, group in groups.items()
        }
        part_groups = {key: g for key, g in part_groups.items() if g}
        report["partitions"][partition] = {
            name: evaluate_selector(name, pick, part_groups)
            for name, pick in selectors.items()
        }

    args.output_dir.mkdir(parents=True, exist_ok=True)
    weights_path = args.output_dir / "residual_mlp.pt"
    torch.save(model.state_dict(), weights_path)
    weights_sha256 = hashlib.sha256(weights_path.read_bytes()).hexdigest()
    manifest = {
        "environment_version": rows[0].get("environment_version", "unknown"),
        "torch_version": torch.__version__,
        "seed": args.seed,
        "epochs": args.epochs,
        "lr": args.lr,
        "hidden": hidden,
        "feature_names": feature_names,
        "normalization": {
            "mean": mean.tolist(),
            "std": std.tolist(),
            "target_mean": y_mean,
            "target_std": y_std,
        },
        "datasets": [
            {
                "path": str(path),
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            }
            for path in args.datasets
        ],
        "weights_file": weights_path.name,
        "weights_sha256": weights_sha256,
    }
    (args.output_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2), encoding="utf-8"
    )
    report["weights_sha256"] = weights_sha256
    report_path = args.output_dir / "gate4_report.json"
    report_path.write_text(
        json.dumps(report, indent=2, sort_keys=True), encoding="utf-8"
    )
    print(json.dumps(report, indent=2, sort_keys=True))
    print(f"Artifacts saved to: {args.output_dir.resolve()}")


if __name__ == "__main__":
    main()
