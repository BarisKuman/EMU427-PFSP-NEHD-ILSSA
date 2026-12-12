"""Compare EXISTING 6-, 20-, 60-second PFSP pilot logs. No solver calls.

Run inside pfsp_experiment_pack (after `python -m pip install matplotlib`):
    python pilot_compare.py
    python pilot_compare.py --root . --out pilot_graphs

Input folders:
    results/pilot_summary.csv, results/pilot_trace.csv
    results_pilot20/pilot_summary.csv, results_pilot20/pilot_trace.csv
    results_pilot60/pilot_summary.csv, results_pilot60/pilot_trace.csv

Outputs: CSV per-run costs, per-group means, convergence curves, cost-quality plots.
"""
from __future__ import annotations
import argparse
import csv
from collections import defaultdict
from bisect import bisect_right
from pathlib import Path
from statistics import mean, stdev


def read_csv(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        raise FileNotFoundError(f"Dosya bulunamadi: {path}")
    with path.open(newline='', encoding='utf-8-sig') as f:
        rows = list(csv.DictReader(f))
    if not rows:
        raise ValueError(f"Bos CSV: {path}")
    return rows


def save_csv(path: Path, rows: list[dict]) -> None:
    if not rows:
        return
    with path.open('w', newline='', encoding='utf-8-sig') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def main() -> None:
    pa = argparse.ArgumentParser(description='Compare already finished PFSP pilot runs (NO solver calls).')
    pa.add_argument('--root', type=Path, default=Path('.'), help='Project folder')
    pa.add_argument('--out', type=Path, default=Path('pilot_graphs'), help='Output folder')
    args = pa.parse_args()
    root = args.root.resolve()
    out = args.out if args.out.is_absolute() else root / args.out
    out.mkdir(parents=True, exist_ok=True)

    try:
        import matplotlib
        matplotlib.use('Agg')
        import matplotlib.pyplot as plt
    except ImportError as exc:
        raise SystemExit('Matplotlib eksik. Terminalde: python -m pip install matplotlib') from exc

    folders = {6: root/'results', 20: root/'results_pilot20', 60: root/'results_pilot60'}
    detail = []
    traces = defaultdict(list)
    for cap, folder in folders.items():
        summaries = read_csv(folder/'pilot_summary.csv')
        events = read_csv(folder/'pilot_trace.csv')
        for r in summaries:
            first = float(r['initial_Cmax'])
            final = float(r['best_Cmax'])
            t = float(r['runtime_s'])
            its = int(r['iterations'])
            if first <= 0 or t <= 0:
                raise ValueError(f'Invalid baseline/runtime: {folder} {r["instance"]}')
            detail.append({
                'group': r['group'], 'instance': r['instance'], 'budget_s': cap,
                'seed': r['seed'], 'actual_runtime_s': round(t, 6),
                'iterations': its, 'iterations_per_s': round(its/t, 3),
                'initial_NEH_D_Cmax': int(first), 'best_Cmax': int(final),
                'improvement_pct': round((first-final)/first*100, 6),
                'best_updates': int(r['best_updates']),
                'last_best_update_s': r['last_best_update_s']
            })
        for e in events:
            traces[(cap, e['group'], e['instance'])].append(
                (float(e['elapsed_s']), float(e['best_makespan']))
            )
    detail.sort(key=lambda r: (tuple(map(int,r['group'].split('_'))), r['instance'], r['budget_s']))
    save_csv(out/'pilot_cost_detail.csv', detail)

    index = defaultdict(dict)
    for r in detail:
        ix = (r['group'], r['instance'])
        index[ix][r['budget_s']] = r
    groups = sorted({r['group'] for r in detail}, key=lambda x: tuple(map(int,x.split('_'))))
    by_group = defaultdict(list)
    for r in detail:
        by_group[(r['group'],r['budget_s'])].append(r)
    aggregate = []
    for grp in groups:
        for cap in folders:
            runs = by_group[(grp,cap)]
            if len(runs) != 3:
                raise ValueError(f'{grp}, {cap}s: expected 3 pilot instances, found {len(runs)}')
            improvements = [r['improvement_pct'] for r in runs]
            aggregate.append({
                'group': grp, 'budget_s': cap, 'n_instances': len(runs),
                'mean_actual_runtime_s': round(mean(r['actual_runtime_s'] for r in runs), 4),
                'mean_iterations': round(mean(r['iterations'] for r in runs), 2),
                'mean_iterations_per_s': round(mean(r['iterations_per_s'] for r in runs),2),
                'mean_initial_NEH_D_Cmax': round(mean(r['initial_NEH_D_Cmax'] for r in runs),2),
                'mean_best_Cmax': round(mean(r['best_Cmax'] for r in runs),2),
                'mean_improvement_pct': round(mean(improvements), 5),
                'sd_improvement_pct': round(stdev(improvements), 5),
                'mean_best_updates': round(mean(r['best_updates'] for r in runs), 2),
            })
    save_csv(out/'pilot_cost_by_group.csv', aggregate)

    # One step-like convergence plot per group, with mean % improvement of 3 runs.
    # Curves are INDEPENDENT runs for budgets 6, 20, 60, not a truncated 60s run.
    for grp in groups:
        fig, ax = plt.subplots(figsize=(10, 5.8))
        for cap in folders:
            runs = by_group[(grp,cap)]
            term = min(r['actual_runtime_s'] for r in runs)
            xs = [term*j/350 for j in range(351)]
            curves = []
            for r in runs:
                events = sorted(traces[(cap,grp,r['instance'])])
                event_times = [a for a,b in events]
                event_costs = [b for a,b in events]
                baseline = r['initial_NEH_D_Cmax']
                # At elapsed 0, no improvement (NEH-D baseline).
                curve = []
                for sec in xs:
                    j = bisect_right(event_times,sec)-1
                    best = event_costs[j] if j >= 0 else baseline
                    curve.append(100*(baseline-best)/baseline)
                curves.append(curve)
            vals=[mean(curve[j] for curve in curves) for j in range(len(xs))]
            ax.step(xs,vals,where='post',linewidth=1.7,
                    label=f'{cap} sn budget (final: {vals[-1]:.3f}%)')
        ax.set_title(f'{grp.replace("_", "×")}: average best-so-far improvement (3 pilot instances)')
        ax.set_xlabel('Elapsed wall-clock time (seconds)')
        ax.set_ylabel('Mean improvement over NEH-D (%)')
        ax.grid(alpha=0.25)
        ax.legend()
        fig.tight_layout()
        fig.savefig(out/f'convergence_{grp}.png',dpi=170)
        plt.close(fig)

        # Cost–quality trade-off: x=actual computational time, y=mean improvement.
        summary = [r for r in aggregate if r['group']==grp]
        times=[r['mean_actual_runtime_s'] for r in summary]
        gain=[r['mean_improvement_pct'] for r in summary]
        fig,ax=plt.subplots(figsize=(8,5.5))
        ax.plot(times,gain,marker='o',linewidth=1.6)
        for cap,x,y in zip(folders,times,gain):
            ax.annotate(f'{cap} s budget', (x,y),xytext=(6,7),textcoords='offset points',fontsize=9)
        ax.set_title(f'{grp.replace("_","×")}: computational cost vs solution quality')
        ax.set_xlabel('Mean observed wall-clock runtime (seconds)')
        ax.set_ylabel('Mean improvement over NEH-D (%)')
        ax.grid(alpha=0.25)
        fig.tight_layout()
        fig.savefig(out/f'cost_quality_{grp}.png',dpi=170)
        plt.close(fig)

    # One figure for computation cost by size, using three budget series.
    fig, ax = plt.subplots(figsize=(12,5.4))
    for cap in folders:
        rows=[r for r in aggregate if r['budget_s']==cap]
        ax.plot([r['group'].replace('_','×') for r in rows],
                [r['mean_iterations'] for r in rows],marker='o',label=f'{cap} s budget')
    ax.set_title('Computational effort: number of completed ILS iterations')
    ax.set_xlabel('Jobs × machines')
    ax.set_ylabel('Mean iterations per run (log scale)')
    ax.set_yscale('log')
    ax.grid(alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(out/'iterations_by_group.png',dpi=170)
    plt.close(fig)

    print('\nCompleted. No optimization was run.')
    print(f'Outputs: {out}')
    print('  pilot_cost_detail.csv           (all 81 instance-budget runs)')
    print('  pilot_cost_by_group.csv         (27 group-budget averages)')
    print('  convergence_*.png              (9 improvement-vs-time plots)')
    print('  cost_quality_*.png             (9 runtime-vs-quality plots)')
    print('  iterations_by_group.png        (overall computational effort)')
    print('\nMean improvement (%) for the 3 pilot instances:')
    print(f'{"Size":<11} {"6s":>10} {"20s":>10} {"60s":>10}')
    ix={(r['group'],r['budget_s']):r['mean_improvement_pct'] for r in aggregate}
    for grp in groups:
        print(f'{grp:<11} {ix[(grp,6)]:>10.4f} {ix[(grp,20)]:>10.4f} {ix[(grp,60)]:>10.4f}')
    print('\nNOTE: Same seeds but different total-budget cooling schedules; trajectories are not identical prefixes.')


if __name__=='__main__':
    main()
