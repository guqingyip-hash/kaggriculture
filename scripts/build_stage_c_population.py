"""Build a mixed Stage-C population from completed multi-environment evidence."""

import argparse, json, random, sys
from collections import defaultdict
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(PROJECT_ROOT))
from farm_agent.unified_genome import crossover_unified_genome, genome_dict, mutate_unified_genome, random_unified_genome, unified_genome_from_dict

def main():
    parser=argparse.ArgumentParser(); parser.add_argument("population",type=Path); parser.add_argument("labels",type=Path); parser.add_argument("--size",type=int,default=250); parser.add_argument("--seed",type=int,default=39400); parser.add_argument("--output",type=Path,required=True); args=parser.parse_args()
    by_id={int(row["genome_id"]):row for row in json.loads(args.population.read_text(encoding="utf-8"))["rows"]}
    grouped=defaultdict(list)
    for line in args.labels.read_text(encoding="utf-8").splitlines():
        if line.strip(): row=json.loads(line); grouped[int(row["genome_id"])].append(row)
    if len(grouped) != len(by_id): raise ValueError(f"incomplete Stage B labels: genomes={len(grouped)} expected={len(by_id)}")
    ranked=sorted(grouped, key=lambda key: sum(float(row["score_difference"]) for row in grouped[key])/len(grouped[key]), reverse=True)
    elite_direct=min(50, max(2, args.size//5))
    local_end=args.size//2
    variance_end=int(args.size*0.7)
    negative_end=int(args.size*0.8)
    volatile=sorted(grouped, key=lambda key: sum((float(row["score_difference"])-sum(float(item["score_difference"]) for item in grouped[key])/len(grouped[key]))**2 for row in grouped[key]), reverse=True)
    controls=list(reversed(ranked))
    elites=[unified_genome_from_dict(by_id[key]["genome"]) for key in ranked[:elite_direct]]
    volatile_genomes=[unified_genome_from_dict(by_id[key]["genome"]) for key in volatile]
    control_genomes=[unified_genome_from_dict(by_id[key]["genome"]) for key in controls]
    rng, rows, seen=random.Random(args.seed), [], set()
    def add(genome, arm):
        key=json.dumps(genome_dict(genome),sort_keys=True)
        if key not in seen and len(rows)<args.size:
            seen.add(key); rows.append({"genome_id":len(rows),"source_arm":arm,"genome":json.loads(key)})
    # Direct high performers preserve known good mechanisms.
    for genome in elites: add(genome,"stage_b_elite")
    # Local offspring exploit around good parent families.
    while len(rows)<local_end:
        first,second=rng.choice(elites),rng.choice(elites)
        add(mutate_unified_genome(crossover_unified_genome(first,second,rng),rng,0.12),"stage_b_local_offspring")
    # High-variance policies teach the surrogate about risk and context sensitivity.
    for genome in volatile_genomes:
        add(genome,"stage_b_high_variance")
        if len(rows)>=variance_end: break
    while len(rows)<variance_end:
        add(mutate_unified_genome(rng.choice(volatile_genomes),rng,0.30),"stage_b_high_variance_mutation")
    # Clearly weak policies remain explicit negative controls.
    for genome in control_genomes:
        add(genome,"stage_b_negative_control")
        if len(rows)>=negative_end: break
    while len(rows)<negative_end:
        add(mutate_unified_genome(rng.choice(control_genomes),rng,0.30),"stage_b_negative_mutation")
    # Remaining rows are fresh global exploration, not descendants of elite families.
    while len(rows)<args.size:
        add(random_unified_genome(rng),"fresh_stratified_exploration")
    payload={"kind":"stage_c_mixed_evidence_ea_population","size":len(rows),"parent_count":len(elites),"rows":rows,
             "arms":{"elite":elite_direct,"local_offspring":local_end-elite_direct,"high_variance":variance_end-local_end,"negative_control":negative_end-variance_end,"fresh_exploration":args.size-negative_end}}
    args.output.parent.mkdir(parents=True,exist_ok=True); args.output.write_text(json.dumps(payload,indent=2),encoding="utf-8")
    print(json.dumps({"output":str(args.output),"size":len(rows),"elite_parents":len(elites)},indent=2))
if __name__=="__main__": main()
