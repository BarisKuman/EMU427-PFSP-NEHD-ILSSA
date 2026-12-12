"""Run with python -m unittest test_correctness.py -v"""
import random
import tempfile
import unittest
from pathlib import Path
from pfsp import Instance, best_insertion, makespan, construct, load_instance, collect_instances, solve


class AlgorithmTests(unittest.TestCase):
    def test_fast_insertion_matches_brute_force(self):
        for n in (3, 5, 10, 20):
            for m in (1, 3, 5, 10):
                for seed in range(15):
                    r = random.Random(seed + 700*n + 100*m)
                    p = tuple(tuple(r.randint(1, 99) for _ in range(n)) for _ in range(m))
                    jobs = list(range(n))
                    r.shuffle(jobs)
                    job = jobs.pop()
                    pos, c = best_insertion(jobs, job, p)
                    raw = [makespan(jobs[:z] + [job] + jobs[z:], p) for z in range(n)]
                    self.assertEqual(c, min(raw))
                    self.assertEqual(pos, raw.index(c))

    def test_neh_and_neh_d_are_feasible(self):
        r=random.Random(92)
        p=tuple(tuple(r.randint(1,99) for _ in range(20)) for _ in range(5))
        ins=Instance('synth',20,5,p,Path('synth'))
        for method in ('neh','neh_d'):
            seq,c=construct(ins,method)
            self.assertEqual(sorted(seq),list(range(20)))
            self.assertEqual(c,makespan(seq,p))
            self.assertEqual(construct(ins,method),(seq,c))

    def test_stochastic_solvers_always_return_best(self):
        r=random.Random(92)
        p=tuple(tuple(r.randint(1,99) for _ in range(20)) for _ in range(5))
        ins=Instance('synth',20,5,p,Path('synth'))
        base=construct(ins,'neh_d')[1]
        for alg in ('ils','ils_sa'):
            run=solve(ins,alg,seconds=0.03,seed=10,swaps=2,trace=True)
            self.assertLessEqual(run.makespan,base)
            self.assertEqual(run.makespan,makespan(run.sequence,p))
            self.assertGreater(run.iterations,0)
            self.assertTrue(all(run.trace[i][1]>run.trace[i+1][1]
                                for i in range(len(run.trace)-1)))

    def test_loader_machine_major_header(self):
        with tempfile.TemporaryDirectory() as td:
            f=Path(td)/'ins_4_3_00.txt'
            f.write_text('4 3 12345 90 80\n1 2 3 4\n5 6 7 8\n9 10 11 12\n')
            ins=load_instance(f)
            self.assertEqual(ins.processing,((1,2,3,4),(5,6,7,8),(9,10,11,12)))

    def test_loader_job_major(self):
        with tempfile.TemporaryDirectory() as td:
            f=Path(td)/'ins_4_3_00.txt'
            f.write_text('4 3\n1 5 9\n2 6 10\n3 7 11\n4 8 12\n')
            ins=load_instance(f)
            self.assertEqual(ins.processing,((1,2,3,4),(5,6,7,8),(9,10,11,12)))

    def test_holdout_is_not_parsed_before_final(self):
        with tempfile.TemporaryDirectory() as td:
            folder=Path(td)
            for i in range(10):
                f=folder/f'ins_4_3_{i:02d}.txt'
                f.write_text('4 3\n1 2 3 4\n5 6 7 8\n9 10 11 12\n'
                             if i<6 else 'SHOULD NOT BE READ BEFORE FINAL!')
            groups=collect_instances(folder,load_indices={0,1,2})
            self.assertIsInstance(groups['4_3'][0],Instance)
            self.assertIsInstance(groups['4_3'][6],Path)
            groups=collect_instances(folder,load_indices={3,4,5})
            self.assertIsInstance(groups['4_3'][3],Instance)
            with self.assertRaises(ValueError):
                collect_instances(folder,load_indices={6,7,8,9})


if __name__=='__main__':
    unittest.main()
