# EMU427 Term Project – Hybrid NEH-D + ILS-SA for PFSP (Groupkarma)

Hacettepe University – Department of Industrial Engineering (Fall 2026)  
**Course:** EMU427 – Heuristic Methods for Optimization  
**Group Name:** Groupkarma  
**Members:** Barış Kuman (Contact Person), Semih Bora Çiftçi, Denys Şen, İlhan Emre Can, Kaan Sönmez

## Project Overview
This repository contains the source code, Taillard (1993) benchmark instances, and raw computational results for our hybrid **NEH-D + ILS-SA** metaheuristic solving the Permutation Flowshop Scheduling Problem ($F_m \mid prmu \mid C_{\max}$).

## Repository Structure
- `src/`: Python implementation of Standard NEH, NEH-D, Taillard $O(nm)$ insertion acceleration, pure ILS, and Hybrid NEH-D + ILS-SA.
- `instances/`: 90 Taillard (1993) benchmark instances across 9 size groups (`20×5` through `100×20`), strictly partitioned into:
  - Pilot set (`00–02`, 27 instances)
  - Two-stage tuning set (`03–05`, 27 instances)
  - Hold-out test set (`06–09`, 36 instances)
- `results/`:
  - `pilot_cost_by_group.csv` & `pilot_cost_detail.csv`: Pilot time-budget analysis (6 s, 20 s, 60 s).
  - `tuning_coarse.csv` & `tuning_full.csv`: Two-stage equal-budget parameter tuning results.
  - `final_runs.csv` & `final_runs_with_bks.csv`: Raw seed-level hold-out results (1,152 runs across 36 instances, 10 seeds per stochastic method) with updated Best-Known Solutions (BKS).
  - `final_summary.csv` & `final_summary_with_bks.csv`: Group-level aggregated performance metrics.
  - `sa_vs_ils_paired.csv`: Paired head-to-head ablation results (ILS-SA vs. pure ILS).
  - `plots/`: Convergence curves, cost–quality trade-off plots, RPD comparison, and paired ablation figures.

## Experimental Environment
- **Python:** 3.14.8
- **CPU:** 12th Gen Intel Core i5-12450H
- **RAM:** 16 GB (15.67 GB usable)
- **OS:** Microsoft Windows 11 Home Single Language (Build 10.0.26300)

## Installation & Execution
1. Install dependencies:
   ```bash
   pip install -r requirements.txt
