# Hybrid NEH-D + ILS-SA for Permutation Flowshop Scheduling

**EMU427 — Heuristic Methods for Optimization | Term Project**  
Hacettepe University, Department of Industrial Engineering | Fall 2026  
**Groupkarma:** Barış Kuman, Semih Bora Çiftçi, Denys Şen, İlhan Emre Can, Kaan Sönmez

[Final report (PDF)](EMU427_Kuman_Ciftci_Sen_Can_Sonmez_FINAL.pdf) · [Final experimental results](results/final_runs_with_bks.csv) · [Statistical analysis](results/sa_vs_ils_paired_updated.csv)

## Project overview

This project investigates a hybrid metaheuristic combining NEH-D initialization, Iterated Local Search (ILS), and Simulated Annealing (SA) acceptance for the permutation flowshop scheduling problem (PFSP). The objective is to minimize makespan. The study evaluates whether temperature-dependent acceptance of worsening solutions provides an advantage over pure ILS under comparable computational budgets.

| Benchmark instances | Final hold-out instances | Final evaluation records | ILS-SA mean RPD |
| :---: | :---: | :---: | :---: |
| **90** | **36** | **1,152** | **0.783%** |

The hybrid achieves competitive solution quality and the lowest overall mean RPD among the five evaluated methods. However, its advantage over the pure ILS baselines is small and not statistically significant overall.

![Mean relative percentage deviation by problem size](results/reproduced/figure6_rpd_updated.png)

## 1. Problem definition

The permutation flowshop scheduling problem, denoted by `F_m | prmu | C_max`, consists of scheduling $n$ jobs on $m$ machines. Every job visits the machines in the same order, and all machines process the jobs according to a common permutation. Each machine processes at most one job at a time, and operations are non-preemptive.

For a permutation $\pi$, the completion time of the job at position $k$ on machine $i$ is computed by

$$
C_{i,k}=\max(C_{i-1,k},C_{i,k-1})+p_{i,\pi_k},
$$

with zero boundary completion times. The objective is

$$
\min_{\pi} C_{\max}(\pi)=\min_{\pi} C_{m,n}.
$$

## 2. Methodology

The proposed method combines constructive initialization, randomized perturbation, insertion-based improvement, and a temperature-dependent acceptance rule.

```mermaid
flowchart TD
    A[NEH-D initialization] --> B[Current and best solution]
    B --> C{Time budget remaining?}
    C -->|Yes| D[Random swap perturbation]
    D --> E[Accelerated insertion improvement]
    E --> F[Metropolis acceptance]
    F --> G[Update current and best solutions]
    G --> C
    C -->|No| H[Return best solution]
```

### Construction and local improvement

- **NEH:** sorts jobs by descending total processing time and inserts each job into the position giving the smallest partial makespan.
- **NEH-D:** uses the sum of the mean and sample standard deviation of each job's processing times as its priority, followed by the same insertion procedure.
- **Perturbation:** applies a configurable number of random swaps, ensuring a changed permutation.
- **Local improvement:** visits jobs in random order in a single insertion-improvement pass. Taillard's head–tail acceleration evaluates all insertion positions in $O(nm)$ time for one job in a sequence of up to $n$ jobs.

### SA acceptance and time-normalized cooling

Let $\Delta=C_{\max}(s')-C_{\max}(s)$ be the change in makespan between the candidate and current solutions. Improving and equal-cost candidates are accepted; worsening candidates are accepted with probability

$$
P(\mathrm{accept})=\exp(-\Delta/T),\qquad \Delta>0.
$$

The temperature decreases according to the fraction of the computational budget elapsed:

$$
T(t)=T_0\alpha^{L\min(1,t/t_{\max})},\qquad L=100,
$$

where $T_0=c_T\bar p$ and $\bar p$ is the mean processing time of the instance. The time-normalized schedule allows comparable cooling progress across problem sizes with different iteration speeds. The best solution is tracked independently of the current solution.

### Compared methods

| Method | Description |
| --- | --- |
| NEH | Standard constructive heuristic |
| NEH-D | Mean-plus-dispersion constructive heuristic |
| ILS_same_d | Pure ILS using the perturbation strength selected for ILS-SA |
| ILS_tuned | Pure ILS with independently tuned perturbation strength |
| ILS-SA | Proposed hybrid using Metropolis acceptance and time-normalized cooling |

Both pure ILS variants use NEH-D initialization and accept non-worsening candidates only. Comparing against both variants helps distinguish the contribution of SA acceptance from the effect of parameter tuning.

## 3. Experimental design

The benchmark comprises 90 Taillard instances, covering all nine combinations of 20, 50 and 100 jobs with 5, 10 and 20 machines. Each size group contains ten instances. The partition was established before final evaluation.

| Stage | Instance indices in each group | Instances | Purpose |
| --- | --- | ---: | --- |
| Pilot | `00`–`02` | 27 | Select computational budgets |
| Training / tuning | `03`–`05` | 27 | Select algorithm parameters |
| Final hold-out | `06`–`09` | 36 | Evaluate frozen configurations |

The selected wall-clock budgets are 6 seconds for 20-job instances, 20 seconds for 50-job instances and 100×5, and 60 seconds for 100×10 and 100×20. Each hold-out instance has one deterministic result for NEH, one for NEH-D, and ten seeded runs for each stochastic method:

**36 × (2 + 3 × 10) = 1,152 evaluation records.**

The final seeds are 1–10. Exact settings are recorded in [budgets.json](configs/budgets.json), [seeds.json](configs/seeds.json), and the [frozen experiment configuration](results/frozen_config.json). The hold-out instances are excluded from parameter selection.

## 4. Results and discussion

Solution quality is measured using relative percentage deviation (RPD) from a best-known solution (BKS):

$$
\mathrm{RPD}(\%)=100\frac{C_{\max}-\mathrm{BKS}}{\mathrm{BKS}}.
$$

Lower RPD is better. The overall means below summarize the final hold-out evaluations.

| Method | Overall mean RPD (%) |
| --- | ---: |
| NEH | 3.602 |
| NEH-D | 3.475 |
| ILS_same_d | 0.793 |
| ILS_tuned | 0.788 |
| **ILS-SA** | **0.783** |

The main improvement comes from iterative search relative to the constructive baselines. ILS-SA has a marginally lower mean RPD than either pure ILS variant, but this does not establish general superiority.

| Paired comparison | ILS-SA wins | Ties | Pure ILS wins | Wilcoxon p-value |
| --- | ---: | ---: | ---: | ---: |
| ILS-SA vs. ILS_same_d | 121 | 124 | 115 | 0.663 |
| ILS-SA vs. ILS_tuned | 120 | 125 | 115 | 0.896 |

These comparisons use 360 matched instance–seed pairs per baseline. Neither overall test is significant at the 5% level. The final report also considers instance-level aggregation, confidence intervals and multiple-comparison correction. The results support a competitive hybrid rather than a claim of statistically demonstrated superiority over pure ILS.

Further results: [group-level RPD](results/reproduced/table5_group_rpd.csv) · [instance-level results](results/reproduced/table7_instance_detail.csv) · [paired tests](results/sa_vs_ils_paired_updated.csv).

## 5. Repository structure

| Location | Contents |
| --- | --- |
| [`src/pfsp.py`](src/pfsp.py) | Instance loading, makespan evaluation, construction and optimization methods |
| [`src/experiment.py`](src/experiment.py) | Pilot, tuning and final evaluation workflow |
| [`src/test_correctness.py`](src/test_correctness.py) | Algorithm correctness tests |
| [`src/analyze_results.py`](src/analyze_results.py) | RPD, summary tables, plots and paired statistical analysis |
| [`src/check_package.py`](src/check_package.py) | Dataset, configuration and result integrity checks |
| [`instances/`](instances/) | 90 benchmark problem files |
| [`configs/`](configs/) | Computational budgets, seeds and parameter summary |
| [`data/`](data/) | Dated BKS reference data and integrity checksums |
| [`results/`](results/) | Pilot, tuning, frozen configuration and final evaluation data |
| [`results/plots/`](results/plots/) | Performance and convergence plots |
| [`results/reproduced/`](results/reproduced/) | Analysis tables and final RPD figure |
| [Final report](EMU427_Kuman_Ciftci_Sen_Can_Sonmez_FINAL.pdf) | Full academic methodology, experiments and discussion |

## 6. Installation and reproducibility

Clone the repository and run the following commands from its root directory:

```bash
git clone https://github.com/BarisKuman/EMU427-PFSP-NEHD-ILSSA.git
cd EMU427-PFSP-NEHD-ILSSA
python -m pip install -r requirements.txt
```

Use a Python version compatible with the listed dependencies. The analysis package was validated with Python 3.13.5, NumPy 2.3.5, pandas 2.2.3, SciPy 1.17.0 and Matplotlib 3.10.8.

### Verify the code and reproduce the reported analysis

```bash
python src/test_correctness.py
python src/experiment.py inspect --data instances
python src/check_package.py
python src/analyze_results.py --check
```

The integrity check verifies the instance set, frozen training hashes, parameter and seed coverage, BKS references and recorded file checksums. The analysis command recomputes the summary, paired tests and final tables/figure from the recorded makespans, checks them against the published tables, and writes outputs to `results/reproduced/`. Small paired groups without zero differences use the exact Wilcoxon method for consistent statistical computation. No optimization rerun is necessary for these checks.

### Repeat the final optimization experiment (optional)

A new full evaluation is computationally expensive. Use a separate, initially empty output directory and copy the frozen configuration before launching the runner. The following preparation command is platform-independent:

```bash
python -c "from pathlib import Path; import shutil; p=Path('new_results'); p.mkdir(exist_ok=False); shutil.copy2('results/frozen_config.json', p/'frozen_config.json')"
python src/experiment.py final --data instances --out new_results --unlock-final --final-seeds 10 --references data/holdout_bks_references.csv
```

Do not run a new evaluation in `results/`. The algorithm uses elapsed wall-clock time, so another machine can complete a different number of iterations and produce different solutions even with the same seeds. Reproducing the statistical analysis from the recorded runs is distinct from repeating the optimization experiment.

## 7. Reference data and academic report

The benchmark reference values are documented in the [90-instance BKS table](data/taillard_bks_2026-11-18.csv) and the [36-instance hold-out reference table](data/holdout_bks_references.csv). These tables record the supplied Brunner v13 (2026-11-18) source attribution and reported lower bounds. BKS values are used as reference values, not as independently certified global optima.

The full [final project report (PDF)](EMU427_Kuman_Ciftci_Sen_Can_Sonmez_FINAL.pdf) provides the mathematical formulation, literature review, algorithm design, parameter selection, statistical analysis, limitations and references.

---

**EMU427 | Groupkarma | Hacettepe University — Industrial Engineering**
