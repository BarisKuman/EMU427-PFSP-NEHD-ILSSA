"""Fast integrity check for the published PFSP package, without rerunning optimization."""
from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GROUPS = ['20_5', '20_10', '20_20', '50_5', '50_10', '50_20',
          '100_5', '100_10', '100_20']


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b''):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    frozen = json.loads((ROOT/'results/frozen_config.json').read_text(encoding='utf-8'))
    human = json.loads((ROOT/'configs/frozen_parameters_summary.json').read_text(encoding='utf-8'))
    seeds = json.loads((ROOT/'configs/seeds.json').read_text(encoding='utf-8'))
    manifest = json.loads((ROOT/'data/original_sha256.json').read_text(encoding='utf-8'))

    for rel, expected in manifest.items():
        file = ROOT/rel
        if not file.exists() or sha256(file) != expected:
            raise ValueError(f'Original file missing or modified: {rel}')
    print(f'[OK] Original-file SHA-256 hashes: {len(manifest)}')

    files = list((ROOT/'instances').glob('ins_*_*_*.txt'))
    if len(files) != 90:
        raise ValueError(f'Expected 90 instances, found {len(files)}')
    if set(frozen['groups']) != set(GROUPS) or frozen.get('cooling_levels') != 100:
        raise ValueError('Frozen config has unexpected groups or cooling levels')
    if len(frozen['data_hashes_train']) != 27:
        raise ValueError('Frozen config must include 27 training hashes')
    for name, expected in frozen['data_hashes_train'].items():
        path = ROOT/'instances'/f'{name}.txt'
        if not path.exists() or sha256(path) != expected:
            raise ValueError(f'Training file hash mismatch: {name}')
    print('[OK] 90 instances and 27 original frozen training hashes')

    for group, conf in frozen['groups'].items():
        h = human['groups'][group.replace('_', 'x')]
        p = conf['ils_sa']['params']
        hp = h['ILS_SA']
        if (conf['seconds'], p['temp_factor'], p['alpha'], p['swaps']) != (h['budget_sec'], hp['c_T'], hp['alpha'], hp['d']):
            raise ValueError(f'Human/frozen configuration disagreement: {group}')
    if seeds['holdout_test_seeds'] != list(range(1,11)):
        raise ValueError('Unexpected 10 final seeds')
    if seeds['partition_indices']['holdout_test'] != ['06','07','08','09']:
        raise ValueError('Unexpected final partition')
    print('[OK] Frozen parameters, documented budgets and seed policy agree')

    with (ROOT/'data/holdout_bks_references.csv').open(encoding='utf-8-sig', newline='') as f:
        bks = {r['instance']: int(r['reference_value']) for r in csv.DictReader(f)}
    if len(bks) != 36:
        raise ValueError(f'Expected 36 BKS references, found {len(bks)}')

    with (ROOT/'results/final_runs_with_bks.csv').open(encoding='utf-8-sig',newline='') as f:
        rows = list(csv.DictReader(f))
    if len(rows) != 1152:
        raise ValueError(f'Expected 1152 raw records, found {len(rows)}')
    coverage = {}
    for row in rows:
        instance = row['instance']
        if instance not in bks or int(row['bks_value']) != bks[instance]:
            raise ValueError(f'Reference mismatch for {instance}')
        if row['reference_type'] != 'BKS':
            raise ValueError(f'Incorrect reference_type: {instance}')
        key = (instance, row['algorithm'])
        coverage.setdefault(key, set())
        seed = int(row['seed'])
        if seed in coverage[key]:
            raise ValueError(f'Duplicate seed {seed}: {key}')
        coverage[key].add(seed)
        group = row['group']
        frozen_group = frozen['groups'][group]
        if row['algorithm'] in ('ILS-SA','ILS_same_d','ILS_tuned'):
            expected = frozen_group['ils_sa']['params'] if row['algorithm'] == 'ILS-SA' else ({'swaps': frozen_group['ils_sa']['params']['swaps']} if row['algorithm'] == 'ILS_same_d' else frozen_group['ils']['params'])
            if json.loads(row['params']) != expected:
                raise ValueError(f'Run parameters differ from frozen config: {instance}, {row["algorithm"]}')
        if abs(100 * (int(row['makespan']) / bks[instance] - 1) - float(row['gap_pct_to_reference'])) > 1.1e-6:
            raise ValueError(f'RPD mismatch: {instance}')
    expected_seeds = {'NEH':{0}, 'NEH-D':{0},
                      'ILS-SA':set(range(1,11)), 'ILS_same_d':set(range(1,11)),
                      'ILS_tuned':set(range(1,11))}
    for inst in bks:
        for alg, wanted in expected_seeds.items():
            if coverage.get((inst, alg)) != wanted:
                raise ValueError(f'Missing or extra seed: {inst}, {alg}')
    print('[OK] 1152 results: exact seed coverage, frozen parameters and 36 BKS values')
    print('[OK] Package integrity checks passed. No optimization rerun performed.')


if __name__ == '__main__':
    main()
