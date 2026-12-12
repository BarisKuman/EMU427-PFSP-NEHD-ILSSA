"""EMU427 fair, staged, wall-clock-based Taillard benchmark experiment.

    python experiment.py inspect --data data
    python experiment.py pilot --data data --out results --pilot-cap 6
    # Inspect/edit results/budgets.json before tuning.
    python experiment.py tune --data data --out results
    python experiment.py final --data data --out results --unlock-final

Strict partitions per size group: 00-02 pilot TEST, 03-05 TRAIN, 06-09 FINAL HOLDOUT.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import itertools
import json
import math
import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pfsp import Instance, RunResult, collect_instances, construct, solve, makespan

SPLITS = {'pilot_test': (0, 1, 2), 'train': (3, 4, 5), 'final_holdout': (6, 7, 8, 9)}
VERSION = '1.0.0'


def timestamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def save_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + '.tmp')
    tmp.write_text(json.dumps(value, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    tmp.replace(path)


def load_json(path: Path) -> dict:
    if not path.is_file():
        raise FileNotFoundError(f'Missing {path}. Run the preceding stage first.')
    return json.loads(path.read_text(encoding='utf-8'))


def write_csv(path: Path, rows: list[dict]) -> None:
    if not rows:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', newline='', encoding='utf-8-sig') as handle:
        w = csv.DictWriter(handle, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def add_csv_row(path: Path, row: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    exists = path.is_file() and path.stat().st_size > 0
    with path.open('a', newline='', encoding='utf-8-sig') as handle:
        w = csv.DictWriter(handle, fieldnames=list(row))
        if not exists:
            w.writeheader()
        w.writerow(row)


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(2**20), b''):
            h.update(block)
    return h.hexdigest()


def parse_list(value: str, typ):
    nums = [typ(x.strip()) for x in value.split(',') if x.strip()]
    if not nums:
        raise ValueError(f'Empty parameter grid: {value!r}')
    return nums


def mean(values):
    return statistics.mean(values) if values else float('nan')


def standard_deviation(values):
    return statistics.stdev(values) if len(values) > 1 else 0.0


def references_from_csv(path: str | None) -> dict[str, dict]:
    if not path:
        return {}
    lookup = {}
    with Path(path).open('r', newline='', encoding='utf-8-sig') as f:
        for row in csv.DictReader(f):
            key = row.get('instance', '').strip()
            if not key:
                raise ValueError('Reference CSV needs instance,reference_value,reference_type columns')
            lookup[key] = {'value': float(row['reference_value']),
                           'type': row.get('reference_type', 'best_known')}
    return lookup


def gap_to_reference(inst: Instance, cost: int, refs: dict) -> tuple[str, str]:
    ref = refs.get(inst.name)
    if not ref:
        return '', ''
    return round(100*(cost-ref['value'])/ref['value'], 6), ref['type']


def instance_baselines(inst: Instance) -> dict[str, int]:
    return {name: construct(inst, name)[1] for name in ('neh', 'neh_d')}


def scores_for_candidate(instances: dict[int, Instance], indices: tuple[int, ...],
                         alg: str, params: dict, budget: float, seeds: list[int],
                         cooling_levels: int, adaptive: bool,
                         stagnation_threshold: int) -> tuple[float, list[dict]]:
    """Mean percentage excess over deterministic NEH-D for each instance.

    The reference is NOT a known optimum; this is a normalised TRAINING score.
    Lower is better. Fixed runtime and same seed set for all configurations.
    """
    observations = []
    for ix in indices:
        inst = instances[ix]
        baseline = construct(inst, 'neh_d')[1]
        for seed in seeds:
            r = solve(inst, alg, seconds=budget, seed=seed,
                      temp_factor=params.get('temp_factor', 0.5),
                      alpha=params.get('alpha', 0.95),
                      swaps=params['swaps'], cooling_levels=cooling_levels,
                      adaptive=adaptive, stagnation_threshold=stagnation_threshold)
            observations.append({
                'instance': inst.name, 'seed': seed, 'makespan': r.makespan,
                'neh_d_makespan': baseline,
                'excess_vs_NEH_D_pct': round(100*(r.makespan-baseline)/baseline, 8),
                'elapsed_s': round(r.seconds, 6), 'iterations': r.iterations,
                'accept_worse': r.accepted_worse,
            })
    return mean([r['excess_vs_NEH_D_pct'] for r in observations]), observations


def cmd_inspect(args, groups):
    print('\nFILE AUDIT (only dimensions and file names are checked; no optimisation)')
    for key, grp in groups.items():
        print(f'  {key:>7}: {len(grp):2d} files, '
              f'pilot {[grp[i].name for i in SPLITS["pilot_test"] if i in grp]}, '
              f'train {[grp[i].name for i in SPLITS["train"] if i in grp]}, '
              f'FINAL {[grp[i].name for i in SPLITS["final_holdout"] if i in grp]}')
    print('  Confirm processing-time orientation from one original source TXT before experiments.')


def cmd_pilot(args, groups, out):
    if (out / 'final_runs.csv').exists():
        raise RuntimeError('Final holdout already used. Do not re-calibrate after final testing.')
    if (out / 'frozen_config.json').exists():
        raise RuntimeError('Tuning already frozen. Do not update pilot budgets after tuning.')
    budgets: dict[str, float] = {}
    summary = []
    trace_rows = []
    for key, grp in groups.items():
        last_improvements = []
        late = False
        for ix in SPLITS['pilot_test']:
            inst = grp[ix]
            # Pilot default algorithm/params intentionally fixed from progress report.
            r = solve(inst, 'ils_sa', seconds=args.pilot_cap, seed=100+ix,
                      temp_factor=0.5, alpha=0.95, swaps=2,
                      cooling_levels=args.cooling_levels, adaptive=False, trace=True)
            last_update = r.trace[-1][0] if r.best_updates else 0.0
            last_improvements.append(last_update)
            near_cap = bool(r.best_updates and last_update > 0.8*args.pilot_cap)
            late |= near_cap
            print(f'PILOT {inst.name:18} Cmax {r.starting_makespan} -> {r.makespan}, '
                  f'updates={r.best_updates}, last_update={last_update:.2f}s, '
                  f'iters={r.iterations}', flush=True)
            summary.append({'group':key,'instance':inst.name,'seed':100+ix,
                            'pilot_cap_s':args.pilot_cap,'initial_Cmax':r.starting_makespan,
                            'best_Cmax':r.makespan,'best_updates':r.best_updates,
                            'last_best_update_s':round(last_update,5),
                            'late_improvement_near_cap':near_cap,'iterations':r.iterations,
                            'runtime_s':round(r.seconds,5)})
            for elapsed,cost in r.trace:
                trace_rows.append({'group':key,'instance':inst.name,'elapsed_s':round(elapsed,6),
                                   'best_makespan':cost})
        # A conservative data-driven provisional wall-clock budget, NOT a proof
        # that more time cannot help. Human may edit budgets.json before tuning.
        proposed = max(args.min_seconds, 1.5*max(last_improvements))
        # If best found near cap, our pilot is right-censored: do not shorten it.
        if late:
            proposed = args.pilot_cap
        budget = min(args.pilot_cap, proposed)
        budgets[key] = round(budget, 3)
        print(f' -> recommended {key}: {budget:.3f}s/run '
              f'{"[WARNING: still improving near cap; run larger pilot-cap]" if late else "[editable]"}',flush=True)
    write_csv(out/'pilot_summary.csv', summary)
    write_csv(out/'pilot_trace.csv', trace_rows)
    save_json(out/'budgets.json',{
        '_note':'EDIT group budgets in seconds BEFORE tune. Only pilot 00..02 used. '
                'Recommendations are empirical, not provably sufficient.',
        'created_utc':timestamp(), 'pilot_cap_s':args.pilot_cap,
        'cooling_levels':args.cooling_levels, 'budgets_seconds':budgets,
        'pilot_right_censored_groups': [s['group'] for s in summary if s['late_improvement_near_cap']],
    })
    print(f'\nInspect/edit {out/"budgets.json"}; then run TUNE.')


def cmd_tune(args, groups, out):
    if (out/'final_runs.csv').exists():
        raise RuntimeError('FINAL results exist. Retuning on final holdout would invalidate the experiment.')
    if (out/'frozen_config.json').exists():
        raise RuntimeError('frozen_config.json already exists. Archive results before a fresh tuning study.')
    bdoc = load_json(out/'budgets.json')
    budgets = bdoc['budgets_seconds']
    temps = parse_list(args.temp_grid, float)
    alphas = parse_list(args.alpha_grid, float)
    ds = parse_list(args.swap_grid, int)
    grids = {
        'ils_sa':[{'temp_factor':t,'alpha':a,'swaps':d} for t,a,d in itertools.product(temps,alphas,ds)],
        'ils':[{'swaps':d} for d in ds],
    }
    frozen = {'software_version':VERSION,'created_utc':timestamp(),
              'split':{name:list(v) for name,v in SPLITS.items()},
              'cooling_levels':args.cooling_levels, 'adaptive':args.adaptive,
              'stagnation_threshold':args.stagnation_threshold,
              'groups':{},'data_hashes_train':{},
              'metric':'mean % makespan improvement relative to NEH-D, lower is better',
              'methodology':'Coarse 1-seed screening; full 3-seed verification on TRAIN only; '
                            'final data never read by tuning.'}
    coarsepath, fullpath = out/'tuning_coarse.csv', out/'tuning_full.csv'
    if coarsepath.exists() or fullpath.exists():
        raise FileExistsError('Existing tuning CSV files. Use a NEW output directory for another tuning run.')
    for key, grp in groups.items():
        budget = float(budgets[key])
        if budget <= 0:
            raise ValueError(f'Invalid budget for {key}: {budget}')
        stage_budget = max(0.15, budget*args.coarse_fraction)
        print(f'\nTUNING {key} | {budget:.2f}s FULL, {stage_budget:.2f}s COARSE',flush=True)
        chosen = {}
        for alg in ('ils_sa','ils'):
            ranking: list[tuple[float,dict]] = []
            for params in grids[alg]:
                score, obs = scores_for_candidate(grp,SPLITS['train'],alg,params,stage_budget,
                                                   list(range(1,args.coarse_seeds+1)),
                                                   args.cooling_levels,args.adaptive,args.stagnation_threshold)
                ranking.append((score,params))
                add_csv_row(coarsepath,{'group':key,'alg':alg,'params':json.dumps(params,sort_keys=True),
                                        'budget_s':stage_budget,'seeds':args.coarse_seeds,
                                        'mean_excess_vs_NEH_D_pct':round(score,7)})
            ranking.sort(key=lambda x:x[0])
            num_top = args.top_sa if alg=='ils_sa' else args.top_ils
            finalists = [params for _,params in ranking[:num_top]]
            scored=[]
            for params in finalists:
                score,obs = scores_for_candidate(grp,SPLITS['train'],alg,params,budget,
                                                  list(range(1,args.full_seeds+1)),
                                                  args.cooling_levels,args.adaptive,args.stagnation_threshold)
                scored.append((score,params))
                add_csv_row(fullpath,{'group':key,'alg':alg,'params':json.dumps(params,sort_keys=True),
                                       'budget_s':budget,'seeds':args.full_seeds,
                                       'mean_excess_vs_NEH_D_pct':round(score,7)})
                print(f'  {alg:6} {str(params):57} train_score={score:+.4f}%',flush=True)
            best_score, best_params = min(scored,key=lambda x:x[0])
            chosen[alg]={'params':best_params,'train_score_pct':round(best_score,7)}
        frozen['groups'][key]={'seconds':budget, **chosen}
        for ix in SPLITS['train']:
            frozen['data_hashes_train'][grp[ix].name] = file_sha256(grp[ix].path)
        print('FROZEN FOR '+key+': '+json.dumps(chosen,ensure_ascii=False),flush=True)
        # Store partial state for interruption recovery / review, but the final
        # stage refuses this partial file and requires frozen_config.json.
        save_json(out/'tuning_working.json',frozen)
    save_json(out/'frozen_config.json',frozen)
    print(f'\nTUNING DONE: {out/"frozen_config.json"} (do not retune after final reveal).')


def summarize(rows:list[dict])->list[dict]:
    grouping = {}
    for r in rows:
        grouping.setdefault((r['group'],r['algorithm']),[]).append(r)
    result=[]
    for (group,algorithm),rs in sorted(grouping.items()):
        gaps=[float(r['gap_pct_to_reference']) for r in rs if r.get('gap_pct_to_reference') not in ('',None)]
        result.append({'group':group,'algorithm':algorithm,
                       'total_runs':len(rs),'instances':len(set(r['instance'] for r in rs)),
                       'mean_makespan':round(mean([float(r['makespan']) for r in rs]),3),
                       'best_makespan':min(int(r['makespan']) for r in rs),
                       'mean_excess_vs_NEH_D_pct':round(mean([float(r['excess_vs_NEH_D_pct']) for r in rs]),5),
                       'std_excess_vs_NEH_D_pct':round(standard_deviation([float(r['excess_vs_NEH_D_pct']) for r in rs]),5),
                       'mean_gap_to_reference_pct':round(mean(gaps),5) if len(gaps)==len(rs) else '',
                       'mean_runtime_s':round(mean([float(r['runtime_s']) for r in rs]),5),
                       'mean_iterations':round(mean([int(r['iterations']) for r in rs]),1)})
    return result


def pairwise(rows: list[dict]) -> list[dict]:
    """Matched instance/seed contrast; >0 means SA produced a smaller makespan."""
    index={(r['group'],r['instance'],int(r['seed']),r['algorithm']):r for r in rows}
    output=[]
    for method in ('ILS_same_d','ILS_tuned'):
        matches=[]
        for r in rows:
            if r['algorithm']!='ILS-SA':
                continue
            key=(r['group'],r['instance'],int(r['seed']),method)
            other=index.get(key)
            if other is None:
                continue
            # positive = ILS had larger makespan, so SA won
            dif=(int(other['makespan'])-int(r['makespan']))/int(other['NEH_D_makespan'])*100
            matches.append((r['group'],dif))
        for group in sorted(set(g for g,_ in matches)):
            vals=[v for g,v in matches if g==group]
            output.append({'group':group,'comparison':f'ILS-SA vs {method}',
                           'paired_runs':len(vals),
                           'mean_SA_advantage_pct_of_NEH_D':round(mean(vals),6),
                           'SA_wins':sum(v>0 for v in vals),
                           'ties':sum(v==0 for v in vals),
                           'ILS_wins':sum(v<0 for v in vals)})
    return output


def cmd_final(args, groups, out):
    if not args.unlock_final:
        raise PermissionError('Final holdout is LOCKED. Use --unlock-final only AFTER tuning is frozen.')
    config = load_json(out/'frozen_config.json')
    if set(config['groups']) != set(groups):
        raise ValueError('Group set differs from frozen config; aborting to protect experiment integrity.')
    if (out/'final_runs.csv').exists() and not args.resume_final:
        raise FileExistsError('final_runs.csv already exists. Use --resume-final to continue interrupted final evaluation.')
    if config['cooling_levels'] < 1:
        raise ValueError('Invalid frozen cooling schedule')
    for key,grp in groups.items():
        for ix in SPLITS['train']:
            entry=grp[ix]
            path=entry.path if isinstance(entry,Instance) else entry
            name=path.stem
            if file_sha256(path) != config['data_hashes_train'].get(name):
                raise ValueError(f'TRAIN file changed since tuning: {name}')
    refs=references_from_csv(args.references)
    csvpath=out/'final_runs.csv'
    completed=set()
    if csvpath.exists():
        with csvpath.open('r',newline='',encoding='utf-8-sig') as f:
            prev=list(csv.DictReader(f))
        completed={(r['group'],r['instance'],r['algorithm'],int(r['seed'])) for r in prev}
        if len(completed)!=len(prev):
            raise ValueError('final_runs.csv contains duplicated run rows; fix before resuming')
        print(f'RESUMING final: {len(completed)} completed rows will be skipped.',flush=True)
    trace_rows=[]
    print('FINAL HOLDOUT UNLOCKED: 06..09. Do not retune after examining these results.',flush=True)
    for key,grp in groups.items():
        conf=config['groups'][key]
        seconds=float(conf['seconds'])
        sa_params=conf['ils_sa']['params']
        ils_params=conf['ils']['params']
        for ix in SPLITS['final_holdout']:
            inst=grp[ix]
            baseline_times={}
            baselines={}
            for baseline_name in ('neh','neh_d'):
                bt=time.perf_counter()
                baselines[baseline_name]=construct(inst,baseline_name)[1]
                baseline_times[baseline_name]=time.perf_counter()-bt
            cases=[('NEH', None, None),('NEH-D',None,None),
                   ('ILS_same_d', 'ils', {'swaps':sa_params['swaps']}),
                   ('ILS_tuned', 'ils', ils_params),
                   ('ILS-SA', 'ils_sa', sa_params)]
            for label,alg,params in cases:
                seeds=[0] if alg is None else list(range(1,args.final_seeds+1))
                for seed in seeds:
                    if (key,inst.name,label,seed) in completed:
                        continue
                    if alg is None:
                        base_name='neh' if label=='NEH' else 'neh_d'
                        cost=baselines[base_name]
                        result=RunResult(label, [], cost, cost,
                                         baseline_times[base_name], 0, 0, 0, 0, 0, [])
                    else:
                        result=solve(inst,alg,seconds=seconds,seed=seed,
                                     temp_factor=params.get('temp_factor',0.5),
                                     alpha=params.get('alpha',0.95),swaps=params['swaps'],
                                     cooling_levels=config['cooling_levels'],
                                     adaptive=config['adaptive'],
                                     stagnation_threshold=config['stagnation_threshold'],
                                     trace=args.save_traces)
                    gap,ref_type=gap_to_reference(inst,result.makespan,refs)
                    row={'group':key,'instance':inst.name,'index':ix,
                         'algorithm':label,'seed':seed,
                         'time_budget_s':seconds if alg else 0.0,
                         'makespan':result.makespan,
                         'NEH_makespan':baselines['neh'],
                         'NEH_D_makespan':baselines['neh_d'],
                         'excess_vs_NEH_D_pct':round(100*(result.makespan-baselines['neh_d'])/baselines['neh_d'],8),
                         'gap_pct_to_reference':gap,'reference_type':ref_type,
                         'runtime_s':round(result.seconds,6),
                         'iterations':result.iterations,
                         'accept_moves':result.accepted,
                         'accept_worse':result.accepted_worse,
                         'best_updates':result.best_updates,
                         'insertion_positions_checked':result.insertion_positions_checked,
                         'sequence_1based':' '.join(str(j+1) for j in result.sequence) if result.sequence else '',
                         'params':json.dumps(params or {},sort_keys=True)}
                    add_csv_row(csvpath,row)
                    if args.save_traces and result.trace:
                        for t,c in result.trace:
                            trace_rows.append({'group':key,'instance':inst.name,
                                               'algorithm':label,'seed':seed,
                                               'seconds':round(t,6),'best_makespan':c})
                    print(f'FINAL {inst.name:17} {label:10} seed={seed:2} '
                          f'Cmax={result.makespan} t={result.seconds:.3f}s',flush=True)
    with csvpath.open('r',newline='',encoding='utf-8-sig') as f:
        rows=list(csv.DictReader(f))
    write_csv(out/'final_summary.csv',summarize(rows))
    write_csv(out/'sa_vs_ils_paired.csv',pairwise(rows))
    if trace_rows:
        trace_path=out/'final_traces.csv'
        if args.resume_final and trace_path.exists():
            for trace_row in trace_rows:
                add_csv_row(trace_path,trace_row)
        else:
            write_csv(trace_path,trace_rows)
    save_json(out/'final_completion.json',{
        'timestamp_utc':timestamp(),'seeds':args.final_seeds,
        'frozen_config_sha256':file_sha256(out/'frozen_config.json'),
        'final_rows':len(rows),'warning':'Do NOT change parameters in response to held-out results.'})
    print(f'\nDONE: {csvpath} and {out/"final_summary.csv"}')


def parser():
    p=argparse.ArgumentParser(description='Reproducible PFSP benchmarking, time-based, with final holdout lock.')
    sub=p.add_subparsers(dest='stage',required=True)
    for name in ('inspect','pilot','tune','final'):
        a=sub.add_parser(name)
        a.add_argument('--data',type=Path,required=True,help='Folder containing ins_N_M_XX.txt files')
        a.add_argument('--out',type=Path,default=Path('results'),help='Output results directory')
        a.add_argument('--allow-incomplete',action='store_true',help='For development only: allow groups missing indices; stages still require their assigned files')
    pilot=sub.choices['pilot']
    pilot.add_argument('--pilot-cap',type=float,default=6.,help='Seconds per PILOT instance for runtime calibration')
    pilot.add_argument('--min-seconds',type=float,default=1.0,help='Minimum proposed runtime, never greater than pilot cap')
    pilot.add_argument('--cooling-levels',type=int,default=100,help='Virtual geometric temperature levels across time budget')
    tune=sub.choices['tune']
    tune.add_argument('--temp-grid',default='0.25,0.5,1.0')
    tune.add_argument('--alpha-grid',default='0.90,0.95,0.99')
    tune.add_argument('--swap-grid',default='1,2,3')
    tune.add_argument('--coarse-fraction',type=float,default=0.25,help='Fraction of per-run time budget used in coarse screening')
    tune.add_argument('--coarse-seeds',type=int,default=1)
    tune.add_argument('--full-seeds',type=int,default=3)
    tune.add_argument('--top-sa',type=int,default=4)
    tune.add_argument('--top-ils',type=int,default=2)
    tune.add_argument('--cooling-levels',type=int,default=100)
    tune.add_argument('--adaptive',action='store_true',help='Enable stagnation-triggered extra swaps (planned research extension)')
    tune.add_argument('--stagnation-threshold',type=int,default=15)
    final=sub.choices['final']
    final.add_argument('--unlock-final',action='store_true',help='Explicitly unseal untouched 06..09 files')
    final.add_argument('--final-seeds',type=int,default=10)
    final.add_argument('--references',type=str,help='Optional CSV instance,reference_value,reference_type')
    final.add_argument('--save-traces',action='store_true')
    final.add_argument('--resume-final',action='store_true',help='Continue a partially written final_runs.csv without rerunning completed cases')
    return p


def main():
    args=parser().parse_args()
    if args.stage=='pilot' and args.pilot_cap<args.min_seconds:
        raise ValueError('pilot-cap must be >= min-seconds')
    if args.stage=='tune' and (args.full_seeds<=0 or args.coarse_seeds<=0 or not 0<args.coarse_fraction<=1):
        raise ValueError('Invalid tuning seeds/coarse-fraction')
    if args.stage=='final' and args.final_seeds<=0:
        raise ValueError('final-seeds must be positive')
    load_indices = {
        'inspect':set(), 'pilot':set(SPLITS['pilot_test']),
        'tune':set(SPLITS['train']), 'final':set(SPLITS['final_holdout'])}[args.stage]
    if args.stage=='final' and not args.unlock_final:
        raise PermissionError('Holdout is locked. Add --unlock-final only when ready for final evaluation.')
    groups=collect_instances(args.data,strict=not args.allow_incomplete,
                             load_indices=load_indices)
    if args.stage in ('pilot','tune','final'):
        for key,grp in groups.items():
            required = SPLITS['pilot_test' if args.stage=='pilot' else ('train' if args.stage=='tune' else 'final_holdout')]
            if any(ix not in grp for ix in required):
                raise ValueError(f'{key} missing files for {args.stage}: {required}')
    out=args.out
    {'inspect':cmd_inspect,'pilot':cmd_pilot,'tune':cmd_tune,'final':cmd_final}[args.stage](args,groups,*([out] if args.stage!='inspect' else []))


if __name__=='__main__':
    try:
        main()
    except (OSError,ValueError,RuntimeError,PermissionError,KeyError) as exc:
        sys.exit(f'ERROR: {exc}')
