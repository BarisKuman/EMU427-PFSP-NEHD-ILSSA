"""Generate FAKE datasets solely for smoke-testing the CLI.

NEVER use these as Taillard benchmark results in the final project report.
"""
from pathlib import Path
import argparse
import random
p=argparse.ArgumentParser()
p.add_argument('--out',type=Path,default=Path('synthetic_smoke_data'))
p.add_argument('--groups',default='20x5,20x10')
a=p.parse_args()
a.out.mkdir(parents=True,exist_ok=True)
for group in a.groups.split(','):
    n,m=map(int,group.lower().strip().split('x'))
    for i in range(10):
        rng=random.Random(7000+i+n*17+m*71)
        matrix=[[rng.randint(1,99) for _ in range(n)] for _ in range(m)]
        f=a.out/f'ins_{n}_{m}_{i:02d}.txt'
        f.write_text(f'{n} {m}\n'+'\n'.join(' '.join(map(str,row)) for row in matrix)+'\n')
print('SYNTHETIC smoke data created in',a.out,'(NOT Taillard)')
