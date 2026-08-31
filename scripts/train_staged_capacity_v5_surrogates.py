"""Fit version-isolated regression, classification, ranking and ensemble V5 surrogates."""

from __future__ import annotations

import argparse
from itertools import combinations
import json
from pathlib import Path

import numpy as np


def flatten(value, prefix="") -> dict[str, float]:
    if isinstance(value, dict):
        output = {}
        for key, item in value.items():
            if key in {"schema_version", "executor_profile"}:
                continue
            output.update(flatten(item, f"{prefix}{key}."))
        return output
    if isinstance(value, bool):
        return {prefix[:-1]: float(value)}
    if isinstance(value, (int, float)):
        return {prefix[:-1]: float(value)}
    raise ValueError(f"non-numeric V5 feature at {prefix[:-1]}")


def matrix(rows, names=None, mean=None, std=None):
    feature_rows = [flatten(row["genome"]) for row in rows]
    names = names or tuple(sorted(feature_rows[0]))
    if any(tuple(sorted(row)) != names for row in feature_rows):
        raise ValueError("inconsistent V5 feature schema")
    x = np.array([[row[name] for name in names] for row in feature_rows], dtype=float)
    if mean is None:
        mean, std = x.mean(axis=0), x.std(axis=0)
        std[std == 0.0] = 1.0
    return (x - mean) / std, names, mean, std


def ridge(x, y, strength=10.0):
    return np.linalg.solve(x.T @ x + strength * np.eye(x.shape[1]), x.T @ y)


def logistic(x, y, strength=1.0, steps=500):
    weights = np.zeros(x.shape[1])
    for _ in range(steps):
        p = 1.0 / (1.0 + np.exp(-np.clip(x @ weights, -30, 30)))
        weights -= 0.08 * ((x.T @ (p-y)) / len(x) + strength * weights / len(x))
    return weights


def split(rows):
    rng = np.random.default_rng(20260831)
    order = rng.permutation(len(rows)); first, second = int(.70*len(rows)), int(.85*len(rows))
    return [rows[i] for i in order[:first]], [rows[i] for i in order[first:second]], [rows[i] for i in order[second:]]


def predict(model, genome):
    features = flatten(genome)
    x = np.array([features[name] for name in model["feature_names"]])
    x = (x - np.array(model["feature_mean"])) / np.array(model["feature_std"])
    if model.get("intercept"):
        x = np.concatenate(([1.0], x))
    value = float(x @ np.array(model["weights"]))
    return float(np.expm1(value)) if model["kind"] == "log_cash" else float(1/(1+np.exp(-np.clip(value, -30, 30))) if model["kind"] == "classifier" else value)


def train_base(rows):
    x, names, mean, std = matrix(rows); x1 = np.column_stack([np.ones(len(x)), x])
    cash = np.array([row["mean_score"] for row in rows]); threshold = float(np.quantile(cash, .75))
    regression = {"kind":"log_cash","feature_names":list(names),"feature_mean":mean.tolist(),"feature_std":std.tolist(),"weights":ridge(x1,np.log1p(cash)).tolist(),"intercept":True}
    classifier = {"kind":"classifier","feature_names":list(names),"feature_mean":mean.tolist(),"feature_std":std.tolist(),"weights":logistic(x1,(cash>=threshold).astype(float)).tolist(),"intercept":True}
    pairs = list(combinations(range(len(rows)),2)); rng=np.random.default_rng(20260831)
    if len(pairs)>50000: pairs=[pairs[i] for i in rng.choice(len(pairs),50000,replace=False)]
    dx, dy = [], []
    for a,b in pairs:
        direction=np.sign(cash[a]-cash[b])
        if direction: dx.append(x[a]-x[b]);dy.append(direction)
    ranker={"kind":"ranker","feature_names":list(names),"feature_mean":np.zeros(len(names)).tolist(),"feature_std":np.ones(len(names)).tolist(),"weights":ridge(np.vstack(dx),np.array(dy)).tolist(),"intercept":False}
    return {"threshold":threshold,"regression":regression,"classifier":classifier,"ranker":ranker}


def evaluate(bundle, rows):
    actual=np.array([row["mean_score"] for row in rows]); predicted=np.array([predict(bundle["regression"],row["genome"]) for row in rows]); error=np.abs(actual-predicted)
    r2=1-np.sum((actual-predicted)**2)/np.sum((actual-actual.mean())**2)
    probability=np.array([predict(bundle["classifier"],row["genome"]) for row in rows]); truth=actual>=bundle["threshold"]; predicted_class=probability>=.5
    return {"genomes":len(rows),"mae_cash":round(float(error.mean()),3),"r2":round(float(r2),4),"top_quartile_precision":round(float(np.sum(predicted_class&truth)/max(1,np.sum(predicted_class))),4),"top_quartile_recall":round(float(np.sum(predicted_class&truth)/max(1,np.sum(truth))),4)}


def main():
    parser=argparse.ArgumentParser(); parser.add_argument("dataset",type=Path);parser.add_argument("--members",type=int,default=20);parser.add_argument("--output",type=Path,required=True);args=parser.parse_args()
    payload=json.loads(args.dataset.read_text(encoding="utf-8"))
    if payload.get("dataset_schema_version")!="staged_capacity_v5_aggregate_v1": raise ValueError("expected V5 aggregate")
    train, validation, test=split(payload["rows"]); base=train_base(train)
    rng=np.random.default_rng(20260831); members=[]
    for _ in range(args.members): members.append(train_base([train[i] for i in rng.integers(0,len(train),size=len(train))])["regression"])
    def ensemble_metrics(rows):
        actual=np.array([row["mean_score"] for row in rows]); values=np.array([[predict(member,row["genome"]) for member in members] for row in rows]); pred=values.mean(axis=1);err=np.abs(pred-actual);unc=values.std(axis=1)
        return {"mae_cash":round(float(err.mean()),3),"r2":round(float(1-np.sum((actual-pred)**2)/np.sum((actual-actual.mean())**2)),4),"error_uncertainty_correlation":round(float(np.corrcoef(err,unc)[0,1]),4)}
    result={"dataset_schema_version":"staged_capacity_v5_surrogate_v1","dataset":str(args.dataset.resolve()),"split":{"train":len(train),"validation":len(validation),"test":len(test),"seed":20260831},"base":base,"ensemble":members,"metrics":{"base_validation":evaluate(base,validation),"base_test":evaluate(base,test),"ensemble_validation":ensemble_metrics(validation),"ensemble_test":ensemble_metrics(test)}}
    args.output.parent.mkdir(parents=True,exist_ok=True);args.output.write_text(json.dumps(result,indent=2),encoding="utf-8");print(json.dumps({"output":str(args.output.resolve()),"metrics":result["metrics"]},indent=2))


if __name__=="__main__": main()
