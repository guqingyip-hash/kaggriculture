"""Real 2x2 Macro/Execution joint audit with matched seeds and seats."""
from __future__ import annotations
import argparse, json, subprocess, sys
from pathlib import Path
from statistics import mean, pstdev

ROOT=Path(__file__).resolve().parents[1]

def materialize_macro(source: Path, destination: Path) -> Path:
    payload=json.loads(source.read_text(encoding='utf-8'))
    if payload.get('policy_schema_version') == 'unified_v2': return source
    panels=payload.get('panels', [])
    if not panels: raise ValueError('macro artifact must be unified population or nonempty macro panels')
    destination.write_text(json.dumps({'policy_schema_version':'unified_v2','rows':[{'genome_id':0,'source_arm':'joint_audit','generation':0,'genome':panels[0]['genome']}]},indent=2),encoding='utf-8')
    return destination

def main() -> None:
    p=argparse.ArgumentParser()
    p.add_argument("--macro-old",type=Path,required=True);p.add_argument("--macro-new",type=Path,required=True)
    p.add_argument("--execution-old",type=Path,required=True);p.add_argument("--execution-new",type=Path,required=True)
    p.add_argument("--output-dir",type=Path,required=True);p.add_argument("--seeds",type=int,default=4);p.add_argument("--start-seed",type=int,default=99000);p.add_argument("--workers",type=int,default=8);a=p.parse_args()
    combos={"M0_E0":(a.macro_old,a.execution_old),"M1_E0":(a.macro_new,a.execution_old),"M0_E1":(a.macro_old,a.execution_new),"M1_E1":(a.macro_new,a.execution_new)}
    results=[]
    for name,(macro,execution) in combos.items():
        labels=a.output_dir/f"{name}_labels.jsonl"
        a.output_dir.mkdir(parents=True,exist_ok=True)
        population=materialize_macro(macro,a.output_dir/f'{name}_population.json')
        subprocess.run([sys.executable,str(ROOT/'scripts'/'collect_macro_v3_rollouts.py'),str(population),str(execution),'--seeds',str(a.seeds),'--start-seed',str(a.start_seed),'--workers',str(a.workers),'--output',str(labels),'--resume'],check=True)
        rows=[json.loads(line) for line in labels.read_text(encoding='utf-8').splitlines() if line.strip()]
        if any(int(row['agent_error_turns']) for row in rows): raise RuntimeError(f'{name} has Agent errors')
        scores=[float(row['final_score']) for row in rows]
        results.append({'combination':name,'rollouts':len(rows),'mean_score':mean(scores),'p10_score':sorted(scores)[max(0,int(.1*(len(scores)-1)))],'score_stddev':pstdev(scores) if len(scores)>1 else 0.0,'min_score':min(scores),'agent_error_turns':0,'labels':str(labels.resolve())})
    results.sort(key=lambda row:(row['mean_score']-row['score_stddev'],row['p10_score']),reverse=True)
    report={'schema':'joint_audit_v3_1','heldout_seeds':a.seeds,'start_seed':a.start_seed,'results':results,'winner':results[0],'real_rollouts_only':True}
    a.output_dir.mkdir(parents=True,exist_ok=True);(a.output_dir/'joint_audit_report.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps({'report':str((a.output_dir/'joint_audit_report.json').resolve()),'winner':results[0]}))
if __name__=='__main__': main()
