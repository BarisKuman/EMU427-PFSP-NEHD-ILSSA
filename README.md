# EMU427 Term Project | NEH-D + ILS-SA for PFSP

Hacettepe University, Department of Industrial Engineering (Fall 2026)  
Course: EMU427 - Heuristic Methods for Optimization  
Group: Groupkarma  
Members: Barış Kuman, Semih Bora Çiftçi, Denys Şen, İlhan Emre Can, Kaan Sönmez

## Overview

This repository contains our implementation of Standard NEH, NEH-D, Taillard-accelerated insertion local search, pure ILS, and a hybrid **NEH-D + ILS-SA** for permutation flowshop scheduling (`F_m | prmu | C_max`). It includes all 90 Taillard benchmark instances and the archived hold-out results. The **main optimization and experiment code and the original makespan/runtime records have not been changed** by the packaging repair.

The hybrid uses time-normalized geometric cooling,
`T(t) = T0 * alpha ** (100 * min(1, t / budget))`, and Metropolis acceptance for worse ILS proposals. This is not a conventional `T = T * alpha` update after every iteration.

## Repository layout

| Path | Contents |
| --- | --- |
| `src/pfsp.py` | Main algorithms and PFSP makespan evaluation (original, unmodified) |
| `src/experiment.py` | Staged pilot/tuning/final experiment runner (original, unmodified) |
| `src/test_correctness.py` | Original unit tests |
| `src/analyze_results.py` | **Repaired** analysis: verify BKS, RPD, regenerate tables/plot and paired tests |
| `src/check_package.py` | Verify archive integrity, frozen config, seeds, training hashes and archived results |
| `src/plot_results.py`, `src/pilot_compare.py` | Original plotting and pilot utilities |
| `instances/` | 90 Taillard PFSP text instances |
| `results/final_runs_with_bks.csv` | **1,152 archived hold-out records**, including 36 instances and 10 stochastic seeds per algorithm |
| `results/final_summary_with_bks.csv` | Archived group-level summary (45 rows) |
| `results/sa_vs_ils_paired_updated.csv` | Archived paired statistics (20 rows) |
| `results/tuning_coarse.csv`, `results/tuning_full.csv`, `results/pilot_cost_*.csv` | Earlier-stage analysis |
| `results/frozen_config.json` | **Original machine-readable frozen configuration** used by `src/experiment.py` |
| `configs/frozen_parameters_summary.json` | Human-readable copy of the same chosen parameters (not for the experiment runner) |
| `configs/budgets.json`, `configs/seeds.json` | Documented budgets, hold-out and tuning seeds |
| `data/taillard_bks_2026-11-18.csv` | Provided 90-instance BKS/LB reference table, with source attribution and qualification |
| `data/holdout_bks_references.csv` | 36-instance filtered reference table, compatible with `experiment.py --references` |
| `data/original_sha256.json` | SHA-256 of the unmodified core code, archived results and reports |
| `results/plots/` | Archived graphs |
| `results/reproduced/` | Recomputed summary, paired tests, Tables 5/7 and Figure 6 |
| `archive/` | Retired/unused scripts and explicitly deprecated plot variants; **not part of the reproducible workflow** |
| `EMU427_Kuman_Ciftci_Sen_Can_Sonmez_FINAL.pdf/.docx` | Rev 2 final report; unchanged in this repair |

## Installation

From the repository root, using a compatible Python version (the experiments originally report Python 3.14.8):

```bash
python -m pip install -r requirements.txt
```

For reference, the repaired package was validated on Python 3.13.5 with NumPy 2.3.5, pandas 2.2.3, SciPy 1.17.0 and Matplotlib 3.10.8. We do not claim that running a wall-clock algorithm on a different machine reproduces the exact same sequence of results.

## Verify the delivered package (no optimization rerun required)

```bash
python src/test_correctness.py
python src/experiment.py inspect --data instances
python src/check_package.py
python src/analyze_results.py --check
```

`check_package.py` verifies the 90 instance files, frozen training-set SHA-256 hashes, parameter/budget agreement, run-count and seed coverage, the BKS references and the original core-file checksums.

`analyze_results.py --check` recomputes the published summary and paired statistical tests **from the archived makespans**, compares them against the saved tables, and writes fresh tables/figure under `results/reproduced/`. It does not rerun an optimizer or alter original results. Depending on the SciPy version, automatic Wilcoxon method selection can change; our script uses an exact Wilcoxon test for small paired groups with no zero differences to preserve the archived result.

## Experimental design

Exactly 90 Taillard instances in nine `n_m` groups were partitioned **before** hold-out testing:

| Split | Per-group indices | Total instances | Purpose |
| --- | --- | --- | --- |
| Pilot | `00`–`02` | 27 | Determine wall-clock budgets (6/20/60 seconds) |
| Training/tuning | `03`–`05` | 27 | Parameter selection without seeing hold-out |
| Final hold-out | `06`–`09` | 36 | Final comparison, 10 seeds per stochastic algorithm |

Each hold-out instance has 32 archived rows: one NEH, one NEH-D, ten ILS_same_d, ten ILS_tuned and ten ILS-SA. Total: **36 × 32 = 1,152**.

All 27 training instance hashes from the frozen config were verified against the packaged input files. See `configs/budgets.json`, `configs/seeds.json` and `results/frozen_config.json` for the exact budgets, split and algorithm parameters.

### Repeating a complete hold-out study (expensive and generally unnecessary)

For a genuine new run, create an **empty output directory** such as `new_results/`, copy `results/frozen_config.json` into it, and execute:

```bash
python src/experiment.py final --data instances --out new_results --unlock-final --final-seeds 10 --references data/holdout_bks_references.csv
```

**Do not run this in the archived `results/` directory.** This will consume the full wall-clock benchmark budget and may differ slightly on different hardware. It is not required to reproduce the published statistical tables; use `analyze_results.py --check` instead.

## BKS reference and interpretation

`data/taillard_bks_2026-11-18.csv` was provided with the project materials and records the cited *Brunner v13 (2026-11-18)* source and URL, including reported BKS and lower-bound columns. The 36 final BKS values **all match** the values recorded in `results/final_runs_with_bks.csv`. We preserve this dated reference file for provenance but do **not** treat an `LB=BKS` label as independent proof of global optimality.

A recorded makespan of **1234** for `ins_20_5_06` can be verified as feasible, but this alone cannot establish global optimality. The final report accordingly treats the references as **BKS**, not certified optima.

## Notes on the repairs

See `REPAIR_LOG.md` for the exact changes. The core solver, experiment runner, archived runs, summary results and PDF/DOCX report were preserved byte-for-byte. The repaired analysis code replaces the broken standalone helper script. Legacy script versions and explicitly rejected plots were retained under `archive/` for traceability, not execution.
