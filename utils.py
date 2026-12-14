"""Use the same solver runner and limits as the existing benchmark."""

from benchmark_existing import run_one, TIMEOUT, MEMORY_LIMIT, DP_LIMIT


def run_solver(module_name, instance, seed=42):
    """Adapt the benchmark result to the real-world script's report format."""
    status, elapsed, solution, peak, error = run_one(module_name, instance, seed)
    # A failed run has no cover size. Zero would mean a valid empty cover.
    return {
        "status": status,
        "solution": solution,
        "size": len(solution) if status == "ok" else None,
        "time": elapsed,
        "memory": peak,
        "message": error,
    }
