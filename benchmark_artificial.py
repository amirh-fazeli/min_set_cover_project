"""Benchmark the project's trusted, unweighted artificial JSON datasets."""
import csv
import importlib
import json
import multiprocessing as mp
import os
import platform
import random
import statistics as stats
import time
from collections import Counter
from pathlib import Path

import psutil

BASE = Path(__file__).resolve().parent
DATA = BASE / 'datasets' / 'artificial'
OUT = BASE / 'results' / 'results_artificial_simple'
TIMEOUT = 30
MEMORY_LIMIT = 512  # MiB, sampled RSS
DP_LIMIT = 20
SEED = 42
# Five repeats measure timing variation. The two randomized methods get 20 seeds.
ALGORITHMS = {
    'brute_force': 5, 'branch_bound_v1': 5, 'branch_bound_v2': 5,
    'dp_bottom_up': 5, 'dp_top_down': 5, 'greedy': 5,
    'randomized_greedy': 20, 'local_search': 20,
}
# Only completed exact searches can establish the optimum.
EXACT = {'brute_force', 'branch_bound_v1', 'branch_bound_v2',
         'dp_bottom_up', 'dp_top_down'}


def load_instance(path):
    data = json.loads(path.read_text(encoding='utf-8'))
    # Keep subset order unchanged so saved solution indices still refer to the same subsets.
    instance = {'universe': set(data['universe']),
                'subsets': [set(subset) for subset in data['subsets']]}
    return instance, data['metadata']


def valid_cover(instance, solution):
    # Check distinct, in-range indices and full coverage before accepting a result.
    subsets = instance['subsets']
    return (isinstance(solution, list)
            and all(type(i) is int and 0 <= i < len(subsets) for i in solution)
            and len(set(solution)) == len(solution)
            and set().union(*(subsets[i] for i in solution)) == instance['universe'])


def worker(name, instance, seed, pipe):
    try:
        solve = importlib.import_module('algorithms.' + name).solve
        random.seed(seed)
        # Start the solve budget after imports and setup.
        pipe.send('ready')
        start = time.perf_counter()
        solution = solve(instance, seed=seed)
        elapsed = time.perf_counter() - start
        # The operating system can catch memory peaks between samples.
        if platform.system() in ('Darwin', 'Linux'):
            import resource
            peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
            peak /= 1024**2 if platform.system() == 'Darwin' else 1024
        else:
            peak = getattr(psutil.Process().memory_info(), 'peak_wset', 0) / 1024**2
        pipe.send(('ok', elapsed, solution, peak, ''))
    except MemoryError:
        pipe.send(('memory_error', None, None, None, 'MemoryError'))
    except Exception as exc:
        pipe.send(('error', None, None, None, repr(exc)))
    finally:
        pipe.close()


def run_one(name, instance, seed):
    # Bottom-up DP allocates arrays of length 2**n. Record a skip separately from a timeout.
    if name == 'dp_bottom_up' and len(instance['universe']) > DP_LIMIT:
        return 'skipped_memory_risk', None, None, None, 'DP cutoff'
    # A separate process lets the parent stop one run without ending the benchmark.
    ctx = mp.get_context('spawn')
    receive, send = ctx.Pipe(False)
    process = ctx.Process(target=worker, args=(name, instance, seed, send))
    process.start()
    send.close()
    peak = 0
    try:
        monitor = psutil.Process(process.pid)
        deadline = time.monotonic() + 60  # Worker startup is not solver time.
        ready = False
        while time.monotonic() < deadline:
            try:
                peak = max(peak, monitor.memory_info().rss / 1024**2)
            except psutil.NoSuchProcess:
                pass
            if peak > MEMORY_LIMIT:
                return 'memory_limit', None, None, peak, 'RSS limit exceeded'
            if receive.poll(0.01):
                message = receive.recv()
                if message == 'ready':
                    ready = True
                    deadline = time.monotonic() + TIMEOUT
                    continue
                status, elapsed, solution, os_peak, error = message
                # Keep the larger of the sampled peak and the peak reported by the worker.
                peak = max(peak, os_peak or 0)
                if peak > MEMORY_LIMIT:
                    return 'memory_limit', None, None, peak, 'RSS limit exceeded'
                if elapsed is not None and elapsed > TIMEOUT:
                    return 'timeout', None, None, peak, 'Time limit exceeded'
                if status == 'ok' and not valid_cover(instance, solution):
                    return 'invalid_cover', elapsed, None, peak, 'Invalid solution'
                return status, elapsed, solution, peak, error
        return ('timeout' if ready else 'startup_timeout', None, None, peak, 'Time limit exceeded')
    except (EOFError, psutil.NoSuchProcess):
        return 'worker_crash', None, None, peak, 'Worker exited unexpectedly'
    finally:
        # Clean up the worker even when we return early after a timeout.
        if process.is_alive():
            process.terminate()
        process.join(2)
        if process.is_alive():
            process.kill()
            process.join()
        process.close()
        receive.close()


def write_csv(path, rows):
    if rows:
        with path.open('w', newline='', encoding='utf-8') as file:
            writer = csv.DictWriter(file, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)


def summarize(rows):
    summary = []
    for name in sorted({r['instance'] for r in rows}):
        group = [r for r in rows if r['instance'] == name]
        successful = [r for r in group if r['status'] == 'ok']
        # Compare only valid covers of this same instance.
        best = min((r['cover_size'] for r in successful), default=None)
        exact = {r['cover_size'] for r in successful if r['algorithm'] in EXACT}
        # Conflicting exact results or a better heuristic cover make the reference unreliable.
        if len(exact) > 1 or (exact and best < min(exact)):
            reference, kind = None, 'conflict'
        elif exact:
            reference, kind = next(iter(exact)), 'optimal'
        else:
            # The best observed cover is an upper bound on the optimum.
            reference, kind = best, 'best_observed' if best is not None else 'unavailable'
        for row in group:
            row['reference_type'] = kind
            row['reference_size'] = reference
            row['gap_percent'] = (100 * (row['cover_size'] - reference) / reference
                                  if row['status'] == 'ok' and reference else
                                  0.0 if row['status'] == 'ok' and reference == 0 else None)
        for algorithm in ALGORITHMS:
            runs = [r for r in group if r['algorithm'] == algorithm]
            if not runs:
                continue
            ok = [r for r in runs if r['status'] == 'ok']
            # Count all outcomes for completion, and only valid covers for time and quality.
            counts = Counter(r['status'] for r in runs)
            times = [r['runtime_s'] for r in ok]
            sizes = [r['cover_size'] for r in ok]
            gaps = [r['gap_percent'] for r in ok if r['gap_percent'] is not None]
            memory = [r['peak_memory_mib'] for r in ok if r['peak_memory_mib'] is not None]
            all_memory = [r['peak_memory_mib'] for r in runs if r['peak_memory_mib'] is not None]
            first = runs[0]
            summary.append(dict(instance=name, algorithm=algorithm, family=first['family'],
                n=first['n'], m=first['m'], density=first['density'],
                experiments=first['experiments'], target_density=first['target_density'],
                data_seed=first['data_seed'], runs=len(runs),
                successful_runs=len(ok), completion_rate_percent=100*len(ok)/len(runs),
                timeouts=counts['timeout'], memory_limits=counts['memory_limit'],
                skipped_runs=counts['skipped_memory_risk'],
                errors=len(runs)-len(ok)-counts['timeout']-counts['memory_limit']-counts['skipped_memory_risk'],
                mean_runtime_s=stats.mean(times) if times else None,
                median_runtime_s=stats.median(times) if times else None,
                sd_runtime_s=stats.stdev(times) if len(times)>1 else None,
                mean_cover_size=stats.mean(sizes) if sizes else None,
                sd_cover_size=stats.stdev(sizes) if len(sizes)>1 else None,
                best_cover_size=min(sizes) if sizes else None,
                mean_peak_memory_mib=stats.mean(memory) if memory else None,
                max_peak_memory_all_runs_mib=max(all_memory) if all_memory else None,
                reference_type=kind, reference_size=reference,
                mean_gap_percent=stats.mean(gaps) if gaps else None))
    return summary


def main():
    os.environ['PYTHONHASHSEED'] = '0'
    paths = sorted(DATA.glob('*.json'))
    if not paths:
        raise SystemExit('No artificial JSON datasets found')
    OUT.mkdir(parents=True, exist_ok=True)
    if (OUT / 'raw_results.csv').exists():
        raise SystemExit('Results already exist. Choose a new OUT folder.')
    # Record machine details and limits alongside the measurements.
    environment = dict(python=platform.python_version(), platform=platform.platform(),
        cpu_cores=os.cpu_count(), ram_mib=psutil.virtual_memory().total/1024**2,
        timeout=TIMEOUT, memory_limit_mib=MEMORY_LIMIT, dp_limit=DP_LIMIT,
        seed=SEED, repetitions=ALGORITHMS, python_hash_seed=0)
    (OUT / 'environment.json').write_text(json.dumps(environment, indent=2))
    rows = []
    total = len(paths) * sum(ALGORITHMS.values())
    for path in paths:
        instance, meta = load_instance(path)
        n, m = len(instance['universe']), len(instance['subsets'])
        # Use the actual memberships after the generator repaired uncovered elements.
        density = sum(map(len, instance['subsets'])) / (n*m) if n*m else 0
        name = meta['instance_id']
        for repeat in range(1, max(ALGORITHMS.values()) + 1):
            order = [a for a in ALGORITHMS if repeat <= ALGORITHMS[a]]
            # Shuffle reproducibly so the same method does not always run first.
            random.Random(f'{SEED}:{name}:{repeat}').shuffle(order)
            for algorithm in order:
                # Methods in the same repeat receive the same solver seed.
                seed = SEED + repeat - 1
                status, elapsed, solution, peak, error = run_one(algorithm, instance, seed)
                rows.append(dict(instance=name, family='artificial', n=n, m=m,
                    experiments=json.dumps(meta['experiments']),
                    target_density=meta['target_density'], data_seed=meta['seed'],
                    density=density, algorithm=algorithm, repeat=repeat, seed=seed,
                    status=status, runtime_s=elapsed, peak_memory_mib=peak,
                    cover_size=len(solution) if status == 'ok' else None,
                    selected_indices=json.dumps(solution) if status == 'ok' else None,
                    error=error, reference_type=None, reference_size=None, gap_percent=None))
                print(f'[{len(rows)}/{total}] {name} {algorithm}: {status}', flush=True)
                write_csv(OUT / 'raw_results.csv', rows)
        # Once all methods finish, fill in the shared reference and gaps for this instance.
        summary = summarize(rows)
        write_csv(OUT / 'raw_results.csv', rows)
        write_csv(OUT / 'summary.csv', summary)
    print('Finished:', OUT)


if __name__ == '__main__':
    mp.freeze_support()
    main()
