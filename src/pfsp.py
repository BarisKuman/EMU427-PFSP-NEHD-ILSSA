"""PFSP instance loader and reproducible NEH-D / ILS / ILS-SA solvers.

Pure Python, no dependencies. Taillard's head-tail insertion acceleration is used.
All permutations contain zero-based job IDs internally.
"""
from __future__ import annotations

import math
import random
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

FILE_RE = re.compile(r"^ins_(\d+)_(\d+)_(\d{2})\.txt$", re.I)


@dataclass(frozen=True)
class Instance:
    name: str
    jobs: int
    machines: int
    processing: tuple[tuple[int, ...], ...]  # machine-major m x n
    path: Path


def load_instance(path: Path) -> Instance:
    """Load a single Taillard-like numeric file, validating all dimensions.

    Supported: machine-major m*n matrix, job-major n*m matrix, optional
    'n m' or 'n m seed UB LB' header, or a flat numeric body.
    A non-recognized layout is rejected instead of silently guessing.
    """
    path = Path(path)
    mt = FILE_RE.fullmatch(path.name)
    if not mt:
        raise ValueError(f"Expected ins_N_M_XX.txt filename, got {path.name!r}")
    n, m, ix = map(int, mt.groups())
    raw = path.read_text(encoding="utf-8-sig").splitlines()
    rows = []
    for line_no, line in enumerate(raw, start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith(('#', '//', ';')):
            continue
        # Accept annotated Taillard headers beginning with a # only;
        # do not silently skip unexpected prose or malformed values.
        if not re.fullmatch(r'[+\-\d\s,]+', stripped):
            raise ValueError(f"{path.name}:{line_no}: nonnumeric content {stripped[:90]!r}")
        rows.append([int(s) for s in stripped.replace(',', ' ').split()])
    if not rows:
        raise ValueError(f"Empty file: {path.name}")

    # Optional one- or two-line numeric headers. Avoid consuming actual data
    # rows if their leading numbers coincidentally happen to be n,m.
    if (len(rows[0]) in (2, 5) and rows[0][0:2] == [n, m]
            and sum(map(len, rows[1:])) >= n*m):
        rows.pop(0)
    if (rows and len(rows[0]) == 2 and rows[0] == [n, m]
            and sum(map(len, rows[1:])) >= n*m):
        rows.pop(0)
    # If there is an extra numeric metadata header (seed, UB, LB), omit it.
    if rows and len(rows[0]) == 3 and sum(map(len, rows[1:])) == n*m:
        rows.pop(0)

    if len(rows) == m and all(len(row) == n for row in rows):
        p = rows
    elif len(rows) == n and all(len(row) == m for row in rows) and n != m:
        p = [[rows[j][i] for j in range(n)] for i in range(m)]
    else:
        flat = [v for row in rows for v in row]
        if len(flat) != n*m:
            raise ValueError(
                f"{path.name}: expected {m} x {n} processing times ({n*m} numbers), "
                f"but saw row lengths {[len(x) for x in rows[:8]]} "
                f"and total {len(flat)}. Check the TXT format before benchmarking."
            )
        # Flat/ambiguous matrix is interpreted as machine-major, as specified
        # by the progress report. Verify this convention against an example.
        p = [flat[i*n:(i+1)*n] for i in range(m)]
    if any(v <= 0 for row in p for v in row):
        raise ValueError(f"{path.name}: processing times must be positive")
    return Instance(path.stem, n, m, tuple(tuple(row) for row in p), path)


def collect_instances(folder: Path, *, strict: bool = True,
                      load_indices: set[int] | None = None) -> dict[str, dict[int, Instance | Path]]:
    """Group files by (N,M) and 00..09. Default: require all ten per group."""
    folder = Path(folder)
    if not folder.is_dir():
        raise FileNotFoundError(f"Instance directory not found: {folder}")
    groups: dict[str, dict[int, Instance | Path]] = {}
    for f in sorted(folder.rglob('*.txt')):
        match = FILE_RE.fullmatch(f.name)
        if not match:
            continue
        n, m, idx = map(int, match.groups())
        if not 0 <= idx <= 9:
            raise ValueError(f"Invalid index in {f.name}: expected 00..09")
        key = f'{n}_{m}'
        grp = groups.setdefault(key, {})
        if idx in grp:
            raise ValueError(f"Duplicate instance for {key} index {idx:02d}")
        grp[idx] = load_instance(f) if load_indices is None or idx in load_indices else f
    if not groups:
        raise ValueError(f"No ins_N_M_XX.txt files found in {folder}")
    for key, grp in groups.items():
        if strict and set(grp) != set(range(10)):
            missing = sorted(set(range(10)) - set(grp))
            raise ValueError(f"Group {key}: missing indices {missing}. Need 00..09 to run all stages.")
        if not all(k in grp for k in (0, 1, 2)):
            raise ValueError(f"Group {key} needs at least files 00, 01, 02 for pilot.")
    return dict(sorted(groups.items(), key=lambda kv: tuple(map(int, kv[0].split('_')))))


def makespan(seq: list[int], p: tuple[tuple[int, ...], ...]) -> int:
    """O(nm) makespan, including partial sequences."""
    m = len(p)
    c = [0]*m
    for job in seq:
        c[0] += p[0][job]
        for machine in range(1, m):
            c[machine] = max(c[machine], c[machine-1]) + p[machine][job]
    return c[-1]


def best_insertion(base: list[int], job: int,
                   p: tuple[tuple[int, ...], ...]) -> tuple[int, int]:
    """Return (leftmost best insertion position, makespan) in O(len(base)*m).

    Taillard head/tail acceleration; evaluates all positions. O(k*m) total.
    """
    m, k = len(p), len(base)
    head = [[0]*m for _ in range(k+1)]
    for pos, existing in enumerate(base):
        a, b = head[pos], head[pos+1]
        b[0] = a[0] + p[0][existing]
        for machine in range(1, m):
            b[machine] = max(a[machine], b[machine-1]) + p[machine][existing]
    tail = [[0]*m for _ in range(k+1)]
    for pos in range(k-1, -1, -1):
        existing, later, here = base[pos], tail[pos+1], tail[pos]
        here[-1] = later[-1] + p[-1][existing]
        for machine in range(m-2, -1, -1):
            here[machine] = max(later[machine], here[machine+1]) + p[machine][existing]
    best_pos, best_cost = 0, math.inf
    for pos in range(k+1):
        previous = 0
        cost = 0
        h, t = head[pos], tail[pos]
        for machine in range(m):
            previous = max(previous, h[machine]) + p[machine][job]
            cost = max(cost, previous + t[machine])
        if cost < best_cost:  # leftmost position breaks ties
            best_pos, best_cost = pos, cost
    return best_pos, int(best_cost)


def construct(inst: Instance, mode: str) -> tuple[list[int], int]:
    """Standard NEH or NEH-D, consistent tie breaking."""
    p, n, m = inst.processing, inst.jobs, inst.machines
    if mode == 'neh':
        priority = [sum(p[i][j] for i in range(m)) for j in range(n)]
    elif mode == 'neh_d':
        priority = []
        for j in range(n):
            vals = [p[i][j] for i in range(m)]
            mu = sum(vals)/m
            sd = math.sqrt(sum((v-mu)**2 for v in vals)/(m-1)) if m > 1 else 0.0
            priority.append(mu+sd)
    else:
        raise ValueError(f"Unknown construction mode: {mode}")
    order = sorted(range(n), key=lambda j: (-priority[j], j))
    sequence: list[int] = []
    for job in order:
        pos, _ = best_insertion(sequence, job, p)
        sequence.insert(pos, job)
    return sequence, makespan(sequence, p)


@dataclass
class RunResult:
    algorithm: str
    sequence: list[int]
    makespan: int
    starting_makespan: int
    seconds: float
    iterations: int
    accepted: int
    accepted_worse: int
    best_updates: int
    insertion_positions_checked: int
    trace: list[tuple[float, int]]


def solve(inst: Instance, algorithm: str, *, seconds: float, seed: int = 1,
          temp_factor: float = 0.5, alpha: float = 0.95, swaps: int = 2,
          cooling_levels: int = 100, adaptive: bool = False,
          stagnation_threshold: int = 15,
          trace: bool = False) -> RunResult:
    """Time-limited ILS or ILS-SA. No Imax and no iteration-based termination.

    Difference between ILS and ILS-SA: Metropolis acceptance of worse solutions.
    At same params/seed/time, perturbation and local search are identical.
    Temperature schedule is normalized by elapsed fraction of the time budget:
         T(t) = T0 * alpha**(cooling_levels * t/seconds).
    This replaces the per-iteration cooling of the progress report. State this
    methodological change explicitly in the final report.
    """
    if algorithm not in ('ils', 'ils_sa'):
        raise ValueError("algorithm must be 'ils' or 'ils_sa'")
    if seconds <= 0 or swaps < 1 or not (0 < alpha < 1) or temp_factor <= 0:
        raise ValueError("Need seconds>0, swaps>=1, temp_factor>0 and 0<alpha<1")
    rng = random.Random(seed)
    start = time.perf_counter()
    curr, curr_cost = construct(inst, 'neh_d')
    start_cost = curr_cost
    best, best_cost = curr.copy(), curr_cost
    best_updates, accepted, accepted_worse, iterations, checked = 0, 0, 0, 0, 0
    events = [(time.perf_counter()-start, best_cost)] if trace else []
    T0 = temp_factor * (sum(sum(row) for row in inst.processing) / (inst.jobs*inst.machines))
    stagnation = 0
    deadline = start + seconds
    while time.perf_counter() < deadline:
        # Avoid cancelling perturbations; guaranteed to change permutation.
        pert = curr.copy()
        k = min(inst.jobs, swaps)  # number of random transpositions per iteration
        # Each transposition uses distinct *positions*. Repeated pairs allowed,
        # but the final sequence must differ from current.
        attempts = 0
        while True:
            pert[:] = curr
            for _ in range(k):
                a, b = rng.sample(range(inst.jobs), 2)
                pert[a], pert[b] = pert[b], pert[a]
            if pert != curr:
                break
            attempts += 1
            if attempts >= 30:
                # Fallback: force non-identity (important for n=2 and even swaps).
                a, b = rng.sample(range(inst.jobs), 2)
                pert[:] = curr
                pert[a], pert[b] = pert[b], pert[a]
                break
        if adaptive and stagnation >= stagnation_threshold:
            # Additional non-cancelling swaps, bounded perturbation strength.
            extra = min(2, stagnation // max(1, stagnation_threshold))
            for _ in range(extra):
                a, b = rng.sample(range(inst.jobs), 2)
                pert[a], pert[b] = pert[b], pert[a]
            if pert == curr:
                a, b = rng.sample(range(inst.jobs), 2)
                pert[a], pert[b] = pert[b], pert[a]

        # Single-pass randomized insertion improvement from the progress report.
        for job in rng.sample(range(inst.jobs), inst.jobs):
            oldpos = pert.index(job)
            del pert[oldpos]
            pos, cost = best_insertion(pert, job, inst.processing)
            pert.insert(pos, job)
            checked += inst.jobs
        loc_cost = makespan(pert, inst.processing)
        delta = loc_cost - curr_cost
        if algorithm == 'ils':
            take = delta <= 0
        else:
            frac = min(1.0, (time.perf_counter()-start)/seconds)
            temperature = T0 * (alpha ** (cooling_levels*frac))
            take = delta <= 0 or rng.random() < math.exp(-delta/max(temperature, 1e-300))
        if take:
            accepted += 1
            accepted_worse += int(delta > 0)
            curr, curr_cost = pert, loc_cost
        if curr_cost < best_cost:
            best, best_cost = curr.copy(), curr_cost
            best_updates += 1
            stagnation = 0
            if trace:
                events.append((time.perf_counter()-start, best_cost))
        else:
            stagnation += 1
        iterations += 1
    elapsed = time.perf_counter()-start
    if sorted(best) != list(range(inst.jobs)) or makespan(best, inst.processing) != best_cost:
        raise AssertionError('Internal integrity check failed: invalid best schedule')
    return RunResult(algorithm, best, best_cost, start_cost, elapsed,
                     iterations, accepted, accepted_worse, best_updates, checked, events)
