"""Replay representative unified genomes with policy-aware PASS diagnostics."""

import argparse, json, sys
from collections import Counter, defaultdict
from pathlib import Path
from kaggle_environments import make

PROJECT_ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(PROJECT_ROOT))
from farm_agent.controller import agent_with_policy
from farm_agent.execution_diagnostics import assess_policy_pass
from farm_agent.state import AgentState
from farm_agent.unified_genome import unified_genome_from_dict, unified_policy
from scripts.evaluate import RUNS_DIR, resolve_opponents

def main():
    parser = argparse.ArgumentParser(); parser.add_argument("population", type=Path); parser.add_argument("labels", type=Path); parser.add_argument("--opponents", nargs="+", required=True); parser.add_argument("--seed", type=int, default=39300); parser.add_argument("--per-side", type=int, default=2); parser.add_argument("--output", type=Path, required=True); args = parser.parse_args()
    population = {int(row["genome_id"]): row["genome"] for row in json.loads(args.population.read_text(encoding="utf-8"))["rows"]}
    grouped = defaultdict(list)
    for line in args.labels.read_text(encoding="utf-8").splitlines():
        if line.strip(): row=json.loads(line); grouped[int(row["genome_id"])].append(row)
    ranked = sorted(grouped, key=lambda key: sum(float(row["score_difference"]) for row in grouped[key])/len(grouped[key]), reverse=True)
    selected = [("best", key) for key in ranked[:args.per_side]] + [("worst", key) for key in ranked[-args.per_side:]]
    episodes=[]
    for arm, genome_id in selected:
        policy=unified_policy(unified_genome_from_dict(population[genome_id]))
        for opponent_name, opponent in resolve_opponents(args.opponents, RUNS_DIR / "opponents"):
            for seat in (0,1):
                causes, total = Counter(), Counter()
                def candidate(obs):
                    state=AgentState.from_observation(obs); action=agent_with_policy(obs, policy)
                    for unit, unit_action in enumerate([action["farmer"], *action["hands"]]):
                        total["actions"] += 1
                        if unit_action and unit_action[0] != "PASS": total["non_pass"] += 1; continue
                        position=state.positions[unit]; inventory=state.inventories[unit] if unit < len(state.inventories) else {}
                        causes[assess_policy_pass(obs, policy=policy, unit=unit, position=position, inventory=inventory).category] += 1
                    return action
                env=make("kaggriculture", configuration={"episodeSteps":720,"seed":args.seed}, debug=False); env.run([candidate,opponent] if seat==0 else [opponent,candidate])
                episodes.append({"arm":arm,"genome_id":genome_id,"opponent":opponent_name,"seat":seat,"score":float(env.steps[-1][seat].reward or 0),"actions":total["actions"],"non_pass":total["non_pass"],"non_pass_rate":round(total["non_pass"]/max(1,total["actions"]),4),"pass_causes":dict(causes)})
    report={"episodes":episodes,"caveat":"PASS categories reconstruct policy tasks and do not by themselves prove an allocator bug"}; args.output.parent.mkdir(parents=True,exist_ok=True); args.output.write_text(json.dumps(report,indent=2),encoding="utf-8"); print(json.dumps(report,indent=2))
if __name__ == "__main__": main()
