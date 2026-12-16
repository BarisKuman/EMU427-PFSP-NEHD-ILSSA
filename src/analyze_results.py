"""Reproduce hold-out BKS/RPD tables and paired comparisons without rerunning PFSP.

All references are BKS values, not independently certified optima.
This script never changes the algorithm, the recorded makespans, or the raw runs.

Usage from project root:
    python src/analyze_results.py --check
    python src/analyze_results.py --output results/reproduced
"""
from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
GROUPS = ['20_5', '20_10', '20_20', '50_5', '50_10', '50_20',
          '100_5', '100_10', '100_20']
ALGORITHMS = ['NEH', 'NEH-D', 'ILS_same_d', 'ILS_tuned', 'ILS-SA']


def load_and_validate(raw_path: Path, reference_path: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    raw = pd.read_csv(raw_path, encoding='utf-8-sig')
    references = pd.read_csv(reference_path, encoding='utf-8-sig')
    required = {'instance', 'group', 'algorithm', 'seed', 'makespan', 'bks_value',
                'gap_pct_to_reference', 'excess_vs_NEH_D_pct', 'NEH_makespan',
                'NEH_D_makespan', 'runtime_s', 'iterations'}
    missing = required.difference(raw.columns)
    if missing:
        raise ValueError(f'Raw file missing columns: {sorted(missing)}')
    if len(raw) != 1152 or raw.instance.nunique() != 36:
        raise ValueError(f'Unexpected hold-out shape: {len(raw)} rows, '
                         f'{raw.instance.nunique()} instances; expected 1152, 36')
    if raw.duplicated(['instance', 'algorithm', 'seed']).any():
        raise ValueError('Duplicate instance/algorithm/seed found')
    if set(raw.group) != set(GROUPS):
        raise ValueError('Unexpected group set in raw runs')
    expected = {'NEH': {0}, 'NEH-D': {0},
                'ILS_same_d': set(range(1, 11)), 'ILS_tuned': set(range(1, 11)),
                'ILS-SA': set(range(1, 11))}
    for instance, data in raw.groupby('instance'):
        if len(data) != 32:
            raise ValueError(f'{instance} has {len(data)} rows, expected 32')
        for alg, seeds in expected.items():
            actual = set(data.loc[data.algorithm == alg, 'seed'].astype(int))
            if actual != seeds:
                raise ValueError(f'{instance}, {alg}: seeds {actual}, expected {seeds}')
    if references.file_name.duplicated().any():
        raise ValueError('Duplicate BKS source file names')
    bks_map = dict(zip(references.file_name.str.removesuffix('.txt'),
                       references.best_known_makespan_BKS.astype(int)))
    expected_bks = raw.instance.map(bks_map)
    if expected_bks.isna().any():
        raise ValueError('Some instances are absent from the BKS source')
    if not np.array_equal(expected_bks.to_numpy(dtype=int), raw.bks_value.to_numpy(dtype=int)):
        bad = raw.loc[expected_bks.to_numpy(dtype=int) != raw.bks_value.to_numpy(dtype=int),
                      ['instance', 'bks_value']].drop_duplicates()
        raise ValueError(f'BKS source disagrees with raw data:\n{bad}')
    calculated = 100 * (raw.makespan / raw.bks_value - 1)
    if not np.allclose(calculated, raw.gap_pct_to_reference, atol=1.2e-6):
        raise ValueError('Recorded RPD values are inconsistent with makespan/BKS')
    if not (raw['reference_type'] == 'BKS').all():
        raise ValueError('References must be labelled BKS, not proven optima')
    return raw, references


def summary_table(raw: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for group in GROUPS:
        for algorithm in ALGORITHMS:
            data = raw[(raw.group == group) & (raw.algorithm == algorithm)]
            rows.append({
                'group': group, 'algorithm': algorithm,
                'total_runs': len(data), 'instances': data.instance.nunique(),
                'mean_makespan': round(data.makespan.mean(), 3),
                'best_makespan': int(data.makespan.min()),
                'mean_excess_vs_NEH_D_pct': round(data.excess_vs_NEH_D_pct.mean(), 5),
                'std_excess_vs_NEH_D_pct': round(data.excess_vs_NEH_D_pct.std(ddof=1) if len(data)>1 else 0.0, 5),
                'mean_gap_to_reference_pct': round(data.gap_pct_to_reference.mean(), 5),
                'best_of_10_gap_pct': round(data.groupby('instance').gap_pct_to_reference.min().mean(), 5),
                'mean_runtime_s': round(data.runtime_s.mean(), 5),
                'mean_iterations': round(data.iterations.mean(), 1),
            })
    return pd.DataFrame(rows)


def report_table_5(raw: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for group in GROUPS + ['OVERALL']:
        data = raw if group == 'OVERALL' else raw[raw.group == group]
        sa = data[data.algorithm == 'ILS-SA']
        by_alg = lambda a: data.loc[data.algorithm == a, 'gap_pct_to_reference'].mean()
        rows.append({
            'Size': 'Overall Mean' if group == 'OVERALL' else group.replace('_','×'),
            'NEH RPD': by_alg('NEH'), 'NEH-D RPD': by_alg('NEH-D'),
            'ILS-SA Best': sa.groupby('instance').gap_pct_to_reference.min().mean(),
            'ILS-SA Mean': by_alg('ILS-SA'),
            'ILS_same_d': by_alg('ILS_same_d'),
            'ILS_tuned': by_alg('ILS_tuned'),
            'Time (s)': sa.runtime_s.mean(),
            'ILS-SA Iters': sa.iterations.mean(),
        })
    return pd.DataFrame(rows)


def report_table_7(raw: pd.DataFrame, references: pd.DataFrame) -> pd.DataFrame:
    ta_map = dict(zip(references.file_name.str.removesuffix('.txt'), references.taillard_id))
    rows = []
    for group in GROUPS:
        for instance in sorted(raw.loc[raw.group == group, 'instance'].unique()):
            gi = raw[raw.instance == instance]
            sa = gi[gi.algorithm == 'ILS-SA']
            ils = gi[gi.algorithm == 'ILS_tuned']
            rows.append({
                'Instance': instance.removeprefix('ins_'), 'Taillard': ta_map[instance],
                'BKS': int(sa.bks_value.iloc[0]),
                'NEH': int(gi.loc[gi.algorithm == 'NEH', 'makespan'].iloc[0]),
                'NEH-D': int(gi.loc[gi.algorithm == 'NEH-D', 'makespan'].iloc[0]),
                'SA Best': int(sa.makespan.min()),
                'SA Mean': round(sa.makespan.mean(), 1),
                'SA SD': round(sa.makespan.std(ddof=1), 2),
                'SA RPD%': round(sa.gap_pct_to_reference.mean(), 4),
                'ILS RPD%': round(ils.gap_pct_to_reference.mean(), 4),
                'Time (s)': round(sa.runtime_s.mean(), 2),
            })
    return pd.DataFrame(rows)


def paired_table(raw: pd.DataFrame) -> pd.DataFrame:
    sa = raw.loc[raw.algorithm == 'ILS-SA',
                 ['group','instance','seed','makespan','NEH_D_makespan']]
    rows = []
    for baseline in ['ILS_same_d', 'ILS_tuned']:
        other = raw.loc[raw.algorithm == baseline,
                        ['group','instance','seed','makespan']]
        paired = sa.merge(other, on=['group','instance','seed'],
                          how='inner', validate='one_to_one',
                          suffixes=('_sa', '_ils'))
        if len(paired) != 360:
            raise ValueError(f'{baseline} has {len(paired)} pairs; expected 360')
        paired['adv'] = (paired.makespan_ils - paired.makespan_sa) / paired.NEH_D_makespan * 100
        group_rows = []
        for group in GROUPS + ['OVERALL_360']:
            vals = paired.adv.to_numpy() if group == 'OVERALL_360' else paired.loc[paired.group == group, 'adv'].to_numpy()
            mean = float(np.mean(vals))
            sem = float(np.std(vals, ddof=1) / np.sqrt(len(vals)))
            critical = float(stats.t.ppf(0.975, df=len(vals)-1))
            # scipy auto method has changed across versions. The original calculation
            # used the exact distribution for 40 nonzero differences; preserve that.
            method = 'exact' if len(vals) <= 50 and np.count_nonzero(vals) == len(vals) else 'auto'
            _, wilcoxon_p = stats.wilcoxon(vals, zero_method='wilcox',
                                           alternative='two-sided', method=method)
            _, ttest_p = stats.ttest_1samp(vals, 0.0)
            group_rows.append({
                'comparison': f'ILS-SA vs {baseline}', 'group': group,
                'paired_runs': len(vals),
                'SA_wins': int((vals > 0).sum()),
                'ties': int((vals == 0).sum()),
                'ILS_wins': int((vals < 0).sum()),
                'mean_SA_adv_pct_NEH_D': round(mean, 6),
                'CI95_low': round(mean - critical * sem, 6),
                'CI95_high': round(mean + critical * sem, 6),
                'wilcoxon_p': round(float(wilcoxon_p), 6),
                'ttest_p': round(float(ttest_p), 6),
                'holm_wilcoxon_p': np.nan,
            })
        # Holm correction for nine planned size-group comparisons.
        p_values = [r['wilcoxon_p'] for r in group_rows[:9]]
        ordering = np.argsort(p_values)
        monotone = 0.0
        for rank, index in enumerate(ordering):
            monotone = max(monotone, p_values[index] * (len(p_values)-rank))
            group_rows[index]['holm_wilcoxon_p'] = round(min(1.0, monotone), 6)
        rows.extend(group_rows)
    return pd.DataFrame(rows)


def check_published(recomputed: pd.DataFrame, target: Path, name: str) -> None:
    published = pd.read_csv(target, encoding='utf-8-sig')
    if list(recomputed.columns) != list(published.columns) or len(recomputed) != len(published):
        raise ValueError(f'{name} column/row structure differs from archived results')
    for c in recomputed.columns:
        if pd.api.types.is_numeric_dtype(recomputed[c]):
            if not np.allclose(recomputed[c].to_numpy(dtype=float),
                               published[c].to_numpy(dtype=float), atol=5.1e-5,
                               rtol=0, equal_nan=True):
                diff = np.nanmax(np.abs(recomputed[c].to_numpy(dtype=float)-published[c].to_numpy(dtype=float)))
                raise ValueError(f'{name}: column {c!r} differs (max abs diff={diff})')
        elif not recomputed[c].fillna('').astype(str).equals(published[c].fillna('').astype(str)):
            raise ValueError(f'{name}: text column {c!r} differs')
    print(f'[OK] Recomputed {name} matches published file')


def save_figure(t5: pd.DataFrame, destination: Path) -> None:
    d = t5.iloc[:9]
    x = np.arange(9)
    width = 0.20
    fig, ax = plt.subplots(figsize=(10.5, 4.5), dpi=200)
    for offset, column, label, color in [
        (-1.5,'NEH RPD','Standard NEH','#95a5a6'),
        (-0.5,'NEH-D RPD','NEH-D','#5d6d7e'),
        (0.5,'ILS_tuned','NEH-D + ILS (tuned)','#2e86c1'),
        (1.5,'ILS-SA Mean','NEH-D + ILS-SA','#1b4f72'),
    ]:
        ax.bar(x+offset*width, d[column], width, label=label, color=color)
    ax.set_xticks(x, d['Size'])
    ax.set_ylabel('Mean RPD to BKS (%)')
    ax.set_xlabel('Taillard size group (jobs × machines)')
    ax.set_title('Mean RPD Across 36 Hold-Out Instances')
    ax.grid(axis='y', alpha=0.3, linestyle='--')
    ax.set_axisbelow(True)
    ax.legend(loc='upper left')
    fig.tight_layout()
    fig.savefig(destination, dpi=250)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--raw', type=Path, default=ROOT/'results/final_runs_with_bks.csv')
    parser.add_argument('--references', type=Path, default=ROOT/'data/taillard_bks_2026-11-18.csv')
    parser.add_argument('--output', type=Path, default=ROOT/'results/reproduced')
    parser.add_argument('--check', action='store_true', help='Check regenerated summary and paired tests against archived files')
    args = parser.parse_args()
    raw, refs = load_and_validate(args.raw, args.references)
    summaries = summary_table(raw)
    t5 = report_table_5(raw)
    t7 = report_table_7(raw, refs)
    paired = paired_table(raw)
    if args.check:
        check_published(summaries, ROOT/'results/final_summary_with_bks.csv', 'group summary')
        check_published(paired, ROOT/'results/sa_vs_ils_paired_updated.csv', 'paired statistics')
    args.output.mkdir(parents=True, exist_ok=True)
    for filename, table in [
        ('final_summary_with_bks.csv',summaries),
        ('sa_vs_ils_paired_updated.csv',paired),
        ('table5_group_rpd.csv',t5),
        ('table7_instance_detail.csv',t7),
    ]:
        table.to_csv(args.output/filename, index=False, encoding='utf-8-sig')
    save_figure(t5,args.output/'figure6_rpd_updated.png')
    hits = (t7['SA Best']==t7['BKS']).sum()
    print(f'[OK] 1152 original runs verified; 36 references agree with source.')
    print(f'[OK] ILS-SA mean RPD: {t5.iloc[-1]["ILS-SA Mean"]:.3f}%')
    print(f'[OK] BKS matches in at least one ILS-SA run: {hits}/36 (not optimality proofs)')
    print(f'[OK] Reproduced tables and figure in: {args.output}')


if __name__ == '__main__':
    main()
