"""Resumable Macro-only EA with one immutable V3.1 execution incumbent."""
from __future__ import annotations

import argparse
from dataclasses import asdict, fields
import json
from pathlib import Path
import random
import subprocess
import sys
from statistics import mean, pstdev

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from farm_agent.unified_genome_v2 import (
    UnifiedPolicyGenomeV2, mutate_unified_genome_v2, random_unified_genome_v2,
    repair_unified_genome_v2, unified_genome_v2_from_dict,
)
from farm_agent.unified_surrogate_v2 import fit_bundle

PHASE_FIELDS = {
    "cash_to_hire_threshold", "cash_to_land_threshold",
    "livestock_expansion_condition", "market_hold_condition",
    "town_demand_switch_threshold", "endgame_horizon",
    "workload_per_hand_limit",
}


def write(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2), encoding="utf-8")


def force_legacy_profile(genome: UnifiedPolicyGenomeV2) -> UnifiedPolicyGenomeV2:
    # The field remains schema-compatible, but runtime execution is supplied
    # solely by the immutable V3.1 override in collect_macro_v3_rollouts.
    return repair_unified_genome_v2(UnifiedPolicyGenomeV2(**{**asdict(genome), "executor_profile": "E2_transport_chain"}))


def restrict_to_layer(candidate: UnifiedPolicyGenomeV2, reference: UnifiedPolicyGenomeV2, layer: str) -> UnifiedPolicyGenomeV2:
    """Freeze every field outside the selected causal layer."""
    values, fixed = asdict(candidate), asdict(reference)
    if layer == "phase":
        allowed = PHASE_FIELDS
    elif layer == "macro":
        allowed = {field.name for field in fields(UnifiedPolicyGenomeV2)} - PHASE_FIELDS - {
            "executor_profile", "transport_priority_from_day",
            "productive_hours_per_unit", "persistent_task_bonus",
        }
    else:
        raise ValueError("mutable layer must be macro or phase")
    for name in values:
        if name not in allowed:
            values[name] = fixed[name]
    return force_legacy_profile(UnifiedPolicyGenomeV2(**values))


def cross(first: UnifiedPolicyGenomeV2, second: UnifiedPolicyGenomeV2, rng: random.Random) -> UnifiedPolicyGenomeV2:
    values = {item.name: (getattr(first, item.name) if rng.random() < .5 else getattr(second, item.name)) for item in fields(UnifiedPolicyGenomeV2)}
    return force_legacy_profile(UnifiedPolicyGenomeV2(**values))


def population_from_panels(panels: dict, size: int, seed: int, layer: str) -> list[dict]:
    rng = random.Random(seed)
    seeds = [force_legacy_profile(unified_genome_v2_from_dict(row["genome"])) for row in panels["panels"]]
    reference = seeds[0]
    result = []
    while len(result) < size:
        if len(result) < len(seeds): genome, arm = seeds[len(result)], "macro_v3_historical_panel"
        elif rng.random() < .30: genome, arm = restrict_to_layer(random_unified_genome_v2(rng), reference, layer), "macro_v3_random"
        else: genome, arm = restrict_to_layer(mutate_unified_genome_v2(rng.choice(seeds), rng, .18), reference, layer), "macro_v3_local"
        result.append({"genome_id": len(result), "generation": 0, "source_arm": arm, "genome": asdict(genome)})
    return result


def next_population(rows: list[dict], labels: list[dict], seed: int, layer: str) -> list[dict]:
    grouped: dict[str, list[float]] = {}
    for row in labels: grouped.setdefault(str(row["genome_id"]), []).append(float(row["final_score"]))
    ranked = sorted(rows, key=lambda row: mean(grouped.get(str(row["genome_id"]), [-1e9])), reverse=True)
    elite_count = max(1, len(rows)//4); elites = ranked[:elite_count]; rng=random.Random(seed); result=[]
    reference = unified_genome_v2_from_dict(rows[0]["genome"])
    generation=int(rows[0].get("generation",0))+1
    for parent in elites: result.append({**parent,"genome_id":len(result),"generation":generation,"source_arm":"macro_v3_elite"})
    while len(result)<len(rows):
        first=unified_genome_v2_from_dict(rng.choice(elites)["genome"])
        if rng.random()<.2: child,arm=restrict_to_layer(random_unified_genome_v2(rng),reference,layer),"macro_v3_random"
        elif rng.random()<.5: child,arm=restrict_to_layer(mutate_unified_genome_v2(cross(first,unified_genome_v2_from_dict(rng.choice(elites)["genome"]),rng),rng,.10),reference,layer),"macro_v3_cross"
        else: child,arm=restrict_to_layer(mutate_unified_genome_v2(first,rng,.12),reference,layer),"macro_v3_local"
        result.append({"genome_id":len(result),"generation":generation,"source_arm":arm,"genome":asdict(child)})
    return result


def top_panels(labels: list[dict], count: int) -> dict:
    groups: dict[str,list[dict]]={}
    for row in labels: groups.setdefault(json.dumps(row["genome"],sort_keys=True),[]).append(row)
    result=[]
    for key, rows in groups.items():
        scores=[float(row["final_score"]) for row in rows]
        result.append({"macro_policy_id":"macro_"+str(rows[0]["macro_genome_hash"]),"genome":rows[0]["genome"],"rollouts":len(rows),"mean_score":mean(scores),"p10_score":sorted(scores)[max(0,int(.1*(len(scores)-1)))],"score_stddev":pstdev(scores) if len(scores)>1 else 0.0})
    result.sort(key=lambda x:(x["mean_score"]-x["score_stddev"],x["p10_score"]),reverse=True)
    return {"schema":"execution_v3_macro_panels_v1","panels":result[:count]}


def main() -> None:
    p=argparse.ArgumentParser(); p.add_argument("seed_panels",type=Path);p.add_argument("execution",type=Path);p.add_argument("--output-dir",type=Path,required=True);p.add_argument("--cycles",type=int,default=5);p.add_argument("--population-size",type=int,default=64);p.add_argument("--seeds",type=int,default=2);p.add_argument("--workers",type=int,default=8);p.add_argument("--mutable-layer",choices=("macro","phase"),default="macro");p.add_argument("--resume",action="store_true");a=p.parse_args()
    state_path=a.output_dir/"loop_state.json"; panels=json.loads(a.seed_panels.read_text(encoding="utf-8"))
    state=json.loads(state_path.read_text(encoding="utf-8")) if a.resume and state_path.exists() else {"schema":"macro_v3_cycle_loop_v1","iteration":0,"status":"running","completed":[]}
    population=state.get("population") or population_from_panels(panels,a.population_size,97000,a.mutable_layer)
    while state["iteration"]<a.cycles:
        i=int(state["iteration"]); out=a.output_dir/f"cycle_{i:03d}"; pop=out/"population.json"; labels=out/"macro_labels.jsonl"; write(pop,{"policy_schema_version":"unified_v2","rows":population})
        subprocess.run([sys.executable,str(ROOT/"scripts"/"collect_macro_v3_rollouts.py"),str(pop),str(a.execution),"--seeds",str(a.seeds),"--start-seed",str(97000+i*100),"--workers",str(a.workers),"--output",str(labels),"--resume"],check=True)
        rows=[json.loads(line) for line in labels.read_text(encoding="utf-8").splitlines() if line.strip()]
        if any(int(row["agent_error_turns"]) for row in rows): raise RuntimeError("macro V3 cycle has Agent errors")
        surrogate=fit_bundle(rows); write(out/"macro_surrogate.json",surrogate); selected=top_panels(rows,5);write(out/"macro_panels.json",selected)
        state["completed"].append({"iteration":i,"labels":len(rows),"max_score":max(float(row["final_score"]) for row in rows),"macro_panels":str((out/"macro_panels.json").resolve()),"mutable_layer":a.mutable_layer});population=next_population(population,rows,98000+i,a.mutable_layer);state.update({"iteration":i+1,"status":"running","population":population,"mutable_layer":a.mutable_layer});write(state_path,state)
    state["status"]="completed";write(state_path,state)

if __name__=="__main__": main()
