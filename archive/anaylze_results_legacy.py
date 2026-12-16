import pandas as pd
import numpy as np
from scipy import stats
import matplotlib.pyplot as plt

# 0. Verify optimal permutation for ins_20_5_06 gives 1234
with open('ins_20_5_06.txt') as f:
    lines = [line.strip() for line in f if line.strip()]
p = np.array([list(map(int, line.split())) for line in lines[1:]])
opt_seq_1based = [10, 2, 13, 1, 19, 17, 16, 20, 15, 3, 11, 6, 5, 4, 8, 9, 7, 12, 14, 18]
m, n = p.shape
c = [0] * m
for j1 in opt_seq_1based:
    j = j1 - 1
    c[0] += p[0, j]
    for i in range(1, m):
        c[i] = max(c[i], c[i - 1]) + p[i, j]
assert c[-1] == 1234, f"Expected 1234, got {c[-1]}"
print("Verified ins_20_5_06 optimal makespan via DP:", c[-1])

# 1. Load bounds and final runs
bounds = pd.read_csv('pfsp-bounds-filtered.csv')
df = pd.read_csv('final_runs_with_bks.csv')

bounds['group'] = bounds['n'].astype(str) + '_' + bounds['m'].astype(str)
bounds['idx_in_group'] = bounds.groupby('group', sort=False).cumcount()
bounds['repo_inst'] = 'ins_' + bounds['group'] + '_' + bounds['idx_in_group'].astype(str).str.zfill(2)

ub_map = dict(zip(bounds['repo_inst'], bounds['UB']))
lb_map = dict(zip(bounds['repo_inst'], bounds['LB']))
type_map = dict(zip(bounds['repo_inst'], np.where(bounds['LB'] == bounds['UB'], 'Opt*', 'BKS')))
ta_map = dict(zip(bounds['repo_inst'], bounds['instance']))

# Update df
df_upd = df.copy()
df_upd['bks_value'] = df_upd['instance'].map(ub_map)
df_upd['reference_type'] = df_upd['instance'].map(type_map)
df_upd['gap_pct_to_reference'] = ((df_upd['makespan'] - df_upd['bks_value']) / df_upd['bks_value'] * 100.0).round(6)

# Save updated runs CSV
df_upd.to_csv('final_runs_with_bks_updated.csv', index=False, encoding='utf-8-sig')

# 2. Build updated final_summary_with_bks_updated.csv
group_order = ['20_5', '20_10', '20_20', '50_5', '50_10', '50_20', '100_5', '100_10', '100_20']
alg_order = ['NEH', 'NEH-D', 'ILS_same_d', 'ILS_tuned', 'ILS-SA']

summary_rows = []
for grp in group_order:
    for alg in alg_order:
        sub = df_upd[(df_upd['group'] == grp) & (df_upd['algorithm'] == alg)]
        summary_rows.append({
            'group': grp,
            'algorithm': alg,
            'total_runs': len(sub),
            'instances': sub['instance'].nunique(),
            'mean_makespan': round(sub['makespan'].mean(), 3),
            'best_makespan': int(sub['makespan'].min()),
            'mean_excess_vs_NEH_D_pct': round(sub['excess_vs_NEH_D_pct'].mean(), 5),
            'std_excess_vs_NEH_D_pct': round(sub['excess_vs_NEH_D_pct'].std(ddof=1) if len(sub) > 1 else 0.0, 5),
            'mean_gap_to_reference_pct': round(sub['gap_pct_to_reference'].mean(), 5),
            'best_of_10_gap_pct': round(sub.groupby('instance')['gap_pct_to_reference'].min().mean(), 5),
            'mean_runtime_s': round(sub['runtime_s'].mean(), 5),
            'mean_iterations': round(sub['iterations'].mean(), 1)
        })
pd.DataFrame(summary_rows).to_csv('final_summary_with_bks_updated.csv', index=False, encoding='utf-8-sig')

# 3. Print Table 5 (Group-Level Hold-Out Performance)
t5_rows = []
for grp in group_order:
    g = df_upd[df_upd['group'] == grp]
    sa = g[g['algorithm'] == 'ILS-SA']
    t5_rows.append({
        'Size': grp.replace('_', '×'),
        'NEH RPD': g[g['algorithm'] == 'NEH']['gap_pct_to_reference'].mean(),
        'NEH-D RPD': g[g['algorithm'] == 'NEH-D']['gap_pct_to_reference'].mean(),
        'ILS-SA Best': sa.groupby('instance')['gap_pct_to_reference'].min().mean(),
        'ILS-SA Mean': sa['gap_pct_to_reference'].mean(),
        'ILS_same_d': g[g['algorithm'] == 'ILS_same_d']['gap_pct_to_reference'].mean(),
        'ILS_tuned': g[g['algorithm'] == 'ILS_tuned']['gap_pct_to_reference'].mean(),
        'Time (s)': sa['runtime_s'].mean(),
        'ILS-SA Iters': sa['iterations'].mean()
    })
t5 = pd.DataFrame(t5_rows)
overall = {
    'Size': 'Overall Mean',
    'NEH RPD': df_upd[df_upd['algorithm'] == 'NEH']['gap_pct_to_reference'].mean(),
    'NEH-D RPD': df_upd[df_upd['algorithm'] == 'NEH-D']['gap_pct_to_reference'].mean(),
    'ILS-SA Best': df_upd[df_upd['algorithm'] == 'ILS-SA'].groupby('instance')['gap_pct_to_reference'].min().mean(),
    'ILS-SA Mean': df_upd[df_upd['algorithm'] == 'ILS-SA']['gap_pct_to_reference'].mean(),
    'ILS_same_d': df_upd[df_upd['algorithm'] == 'ILS_same_d']['gap_pct_to_reference'].mean(),
    'ILS_tuned': df_upd[df_upd['algorithm'] == 'ILS_tuned']['gap_pct_to_reference'].mean(),
    'Time (s)': df_upd[df_upd['algorithm'] == 'ILS-SA']['runtime_s'].mean(),
    'ILS-SA Iters': df_upd[df_upd['algorithm'] == 'ILS-SA']['iterations'].mean()
}
t5_full = pd.concat([t5, pd.DataFrame([overall])], ignore_index=True)
print("\n=== UPDATED TABLE 5 ===")
print(t5_full.to_string(index=False, float_format=lambda x: f"{x:.3f}"))

# Check NEH/NEH-D makespan compression by ILS-SA (for Section 6.1 SDG 9)
sa_all = df_upd[df_upd['algorithm'] == 'ILS-SA']
impr_vs_neh = ((sa_all['NEH_makespan'] - sa_all['makespan']) / sa_all['NEH_makespan'] * 100.0).mean()
impr_vs_nehd = ((sa_all['NEH_D_makespan'] - sa_all['makespan']) / sa_all['NEH_D_makespan'] * 100.0).mean()
print(f"\nMean makespan reduction by ILS-SA: vs NEH = {impr_vs_neh:.3f}%, vs NEH-D = {impr_vs_nehd:.3f}%")

# 4. Print Table 7 (All 36 Hold-Out Instances)
t7_rows = []
for grp in group_order:
    g = df_upd[df_upd['group'] == grp]
    for inst in sorted(g['instance'].unique()):
        gi = g[g['instance'] == inst]
        bks = int(gi['bks_value'].iloc[0])
        rtype = gi['reference_type'].iloc[0]
        neh = int(gi[gi['algorithm'] == 'NEH']['makespan'].iloc[0])
        nehd = int(gi[gi['algorithm'] == 'NEH-D']['makespan'].iloc[0])
        sa = gi[gi['algorithm'] == 'ILS-SA']
        ils_t = gi[gi['algorithm'] == 'ILS_tuned']
        t7_rows.append({
            'Instance': inst.replace('ins_', ''),
            'Taillard': ta_map[inst],
            'BKS': f"{bks}*" if rtype == 'Opt*' else f"{bks}",
            'NEH': neh,
            'NEH-D': nehd,
            'SA Best': int(sa['makespan'].min()),
            'SA Mean': round(sa['makespan'].mean(), 1),
            'SA SD': round(sa['makespan'].std(ddof=1), 2),
            'SA RPD%': f"{sa['gap_pct_to_reference'].mean():.2f}%",
            'ILS RPD%': f"{ils_t['gap_pct_to_reference'].mean():.2f}%",
            'Time': f"{sa['runtime_s'].mean():.1f}s"
        })
t7 = pd.DataFrame(t7_rows)
print("\n=== UPDATED TABLE 7 ===")
print(t7.to_string(index=False))

# Hits count
inst_hits = df_upd[df_upd['algorithm'] == 'ILS-SA'].groupby('instance').agg(
    sa_best=('makespan', 'min'),
    bks=('bks_value', 'first'),
    rtype=('reference_type', 'first'),
    grp=('group', 'first')
).reset_index()
print("\nExact BKS hits by ILS-SA:", (inst_hits['sa_best'] == inst_hits['bks']).sum(), "/ 36")
print("Exact Opt* hits by ILS-SA:", ((inst_hits['sa_best'] == inst_hits['bks']) & (inst_hits['rtype'] == 'Opt*')).sum(), "/ 36")
print("Total Opt* instances in holdout:", (inst_hits['rtype'] == 'Opt*').sum(), "/ 36")
for grp in group_order:
    sub = inst_hits[inst_hits['grp'] == grp]
    print(f"  {grp}: {(sub['sa_best'] == sub['bks']).sum()}/4")

# 5. Build paired stats CSV
sa_only = df_upd[df_upd['algorithm'] == 'ILS-SA']
paired_rows = []
for baseline in ['ILS_same_d', 'ILS_tuned']:
    base = df_upd[df_upd['algorithm'] == baseline]
    mrg = pd.merge(
        sa_only[['group', 'instance', 'seed', 'makespan', 'NEH_D_makespan', 'gap_pct_to_reference']],
        base[['group', 'instance', 'seed', 'makespan', 'gap_pct_to_reference']],
        on=['group', 'instance', 'seed'],
        suffixes=('_sa', '_ils')
    )
    mrg['adv_nehd_pct'] = (mrg['makespan_ils'] - mrg['makespan_sa']) / mrg['NEH_D_makespan'] * 100.0
    mrg['adv_rpd_pct'] = mrg['gap_pct_to_reference_ils'] - mrg['gap_pct_to_reference_sa']
    
    grp_rows = []
    for grp in group_order:
        vals = mrg[mrg['group'] == grp]['adv_nehd_pct'].values
        mean_v = np.mean(vals)
        se_v = np.std(vals, ddof=1) / np.sqrt(len(vals))
        t_crit = stats.t.ppf(0.975, df=len(vals)-1)
        _, w_p = stats.wilcoxon(vals, zero_method='wilcox', alternative='two-sided')
        _, t_p = stats.ttest_1samp(vals, 0.0)
        grp_rows.append({
            'comparison': f'ILS-SA vs {baseline}',
            'group': grp,
            'paired_runs': len(vals),
            'SA_wins': int((vals > 0).sum()),
            'ties': int((vals == 0).sum()),
            'ILS_wins': int((vals < 0).sum()),
            'mean_SA_adv_pct_NEH_D': round(mean_v, 6),
            'CI95_low': round(mean_v - t_crit * se_v, 6),
            'CI95_high': round(mean_v + t_crit * se_v, 6),
            'wilcoxon_p': round(w_p, 6),
            'ttest_p': round(t_p, 6)
        })
    # Holm-Bonferroni across 9 groups
    pvals = [r['wilcoxon_p'] for r in grp_rows]
    order = np.argsort(pvals)
    holm = [0.0] * len(pvals)
    rmax = 0.0
    for rank, idx in enumerate(order):
        rmax = max(rmax, pvals[idx] * (len(pvals) - rank))
        holm[idx] = min(1.0, rmax)
    for i, r in enumerate(grp_rows):
        r['holm_wilcoxon_p'] = round(holm[i], 6)
        paired_rows.append(r)
    
    # Overall 360 runs
    vals_all = mrg['adv_nehd_pct'].values
    mean_v = np.mean(vals_all)
    se_v = np.std(vals_all, ddof=1) / np.sqrt(len(vals_all))
    t_crit = stats.t.ppf(0.975, df=len(vals_all)-1)
    _, w_p = stats.wilcoxon(vals_all, zero_method='wilcox', alternative='two-sided')
    _, t_p = stats.ttest_1samp(vals_all, 0.0)
    paired_rows.append({
        'comparison': f'ILS-SA vs {baseline}',
        'group': 'OVERALL_360',
        'paired_runs': len(vals_all),
        'SA_wins': int((vals_all > 0).sum()),
        'ties': int((vals_all == 0).sum()),
        'ILS_wins': int((vals_all < 0).sum()),
        'mean_SA_adv_pct_NEH_D': round(mean_v, 6),
        'CI95_low': round(mean_v - t_crit * se_v, 6),
        'CI95_high': round(mean_v + t_crit * se_v, 6),
        'wilcoxon_p': round(w_p, 6),
        'ttest_p': round(t_p, 6),
        'holm_wilcoxon_p': np.nan
    })

pd.DataFrame(paired_rows).to_csv('sa_vs_ils_paired_updated.csv', index=False, encoding='utf-8-sig')

# 6. Regenerate Figure 6 (Mean RPD % across 9 groups)
plt.rcParams.update({'font.size': 10, 'axes.edgecolor': '#333333'})
fig, ax = plt.subplots(figsize=(10.5, 4.5), dpi=300)

sizes = t5['Size'].tolist()
x = np.arange(len(sizes))
width = 0.20

b1 = ax.bar(x - 1.5*width, t5['NEH RPD'], width, label='Standard NEH', color='#95a5a6')
b2 = ax.bar(x - 0.5*width, t5['NEH-D RPD'], width, label='NEH-D', color='#5d6d7e')
b3 = ax.bar(x + 0.5*width, t5['ILS_tuned'], width, label='NEH-D + ILS (tuned)', color='#2e86c1')
b4 = ax.bar(x + 1.5*width, t5['ILS-SA Mean'], width, label='NEH-D + ILS-SA', color='#1b4f72')

ax.set_ylabel('Mean RPD to Updated BKS (%)', fontweight='bold')
ax.set_xlabel('Taillard Instance Size Group ($n \\times m$)', fontweight='bold')
ax.set_title('Mean Relative Percentage Deviation (RPD %) Across 36 Hold-Out Test Instances', fontweight='bold', pad=10)
ax.set_xticks(x)
ax.set_xticklabels(sizes)
ax.set_ylim(0, max(t5['NEH RPD'].max(), t5['NEH-D RPD'].max()) * 1.12)
ax.grid(axis='y', linestyle='--', alpha=0.5)
ax.set_axisbelow(True)
ax.legend(frameon=True, facecolor='white', edgecolor='#cccccc', loc='upper left')

plt.tight_layout()
plt.savefig('figure6_rpd_updated.png', dpi=300)
plt.close()
print("\nSaved files: final_runs_with_bks_updated.csv, final_summary_with_bks_updated.csv, sa_vs_ils_paired_updated.csv, figure6_rpd_updated.png")