"""Draw final-report figures from final_summary.csv and final_runs.csv.

Usage: python plot_results.py --results results
Requires matplotlib (pip install matplotlib).
"""
from __future__ import annotations
import argparse
import csv
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

p=argparse.ArgumentParser()
p.add_argument('--results',type=Path,default=Path('results'))
a=p.parse_args()
summary_path=a.results/'final_summary.csv'
if not summary_path.exists():
    raise SystemExit(f'No summary found at {summary_path}; run FINAL first.')
with summary_path.open('r',encoding='utf-8-sig',newline='') as f:
    rows=list(csv.DictReader(f))
groups=sorted(set(r['group'] for r in rows),key=lambda z:tuple(map(int,z.split('_'))))
algorithms=['NEH','NEH-D','ILS_same_d','ILS_tuned','ILS-SA']
lookup={(r['group'],r['algorithm']):r for r in rows}
labels=[x.replace('_','×') for x in groups]

# Normalized comparison: higher = greater improvement over NEH-D.
fig,ax=plt.subplots(figsize=(max(11,len(groups)*1.2),6))
barwidth=0.16
for j,algo in enumerate(algorithms):
    val=[]
    for group in groups:
        r=lookup.get((group,algo))
        val.append(-float(r['mean_excess_vs_NEH_D_pct']) if r else float('nan'))
    ax.bar([i+(j-2)*barwidth for i in range(len(groups))],val,width=barwidth,label=algo)
ax.axhline(0,linewidth=0.8)
ax.set_xticks(range(len(groups)),labels)
ax.set_xlabel('Taillard instance size (jobs × machines)')
ax.set_ylabel('Mean improvement relative to NEH-D (%)')
ax.set_title('Held-out comparison; positive improvement is better')
ax.legend(ncol=3)
fig.tight_layout()
a.results.mkdir(exist_ok=True,parents=True)
fig.savefig(a.results/'fig_01_improvement.png',dpi=180)
plt.close(fig)

fig,ax=plt.subplots(figsize=(max(10,len(groups)),5))
for j,algo in enumerate(['ILS_same_d','ILS_tuned','ILS-SA']):
    val=[float(lookup[(g,algo)]['mean_runtime_s']) if (g,algo) in lookup else float('nan') for g in groups]
    ax.bar([i+(j-1)*0.26 for i in range(len(groups))],val,width=0.26,label=algo)
ax.set_xticks(range(len(groups)),labels)
ax.set_xlabel('Taillard instance size (jobs × machines)')
ax.set_ylabel('Average wall-clock time per run (s)')
ax.set_title('Equal-time-budget search comparison')
ax.legend()
fig.tight_layout()
fig.savefig(a.results/'fig_02_runtime.png',dpi=180)
plt.close(fig)

# Optional RPD plot ONLY if genuine external reference makespans are supplied.
if all(r['mean_gap_to_reference_pct'] for r in rows):
    fig,ax=plt.subplots(figsize=(max(11,len(groups)*1.2),6))
    for j,algo in enumerate(algorithms):
        val=[float(lookup[(g,algo)]['mean_gap_to_reference_pct']) for g in groups]
        ax.bar([i+(j-2)*barwidth for i in range(len(groups))],val,width=barwidth,label=algo)
    ax.set_xticks(range(len(groups)),labels)
    ax.set_xlabel('Taillard instance size (jobs × machines)')
    ax.set_ylabel('Mean gap to supplied reference (%)')
    ax.set_title('Held-out solution quality relative to supplied references')
    ax.legend(ncol=3)
    fig.tight_layout()
    fig.savefig(a.results/'fig_03_reference_gap.png',dpi=180)
    plt.close(fig)
print('Figures saved in',a.results)
