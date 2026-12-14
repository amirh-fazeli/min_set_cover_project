import csv
import sys
from datetime import datetime
from pathlib import Path

BASE = Path(__file__).resolve().parent
# Each inner list is one independent real-world experiment.
DEFAULT_EXPERIMENTS = [
    ["Denmark"],
    ["France"],
    ["Spain", "Portugal"],
    ["Denmark", "Sweden", "Norway", "Finland"],
    ["United States"],
]
DATA = BASE / "datasets" / "real_world"
OUT = BASE / "results" / "results_real_world"

# Column positions in the OpenFlights files 
AIRPORT_ID, AIRPORT_NAME, AIRPORT_CITY, AIRPORT_COUNTRY, AIRPORT_IATA = 0, 1, 2, 3, 4
ROUTE_SOURCE_ID, ROUTE_DEST_ID, ROUTE_STOPS = 3, 5, 7


def load_airports(airports_path):
    """Read airports.dat.

    Returns:
        dict airport_id (str) -> (iata, name, city, country)
    """
    airports = {}
    with open(airports_path, newline="", encoding="utf-8") as f:
        for row in csv.reader(f):            
            airports[row[AIRPORT_ID]] = (
                row[AIRPORT_IATA], row[AIRPORT_NAME],
                row[AIRPORT_CITY], row[AIRPORT_COUNTRY],
            )
    return airports


def load_connections(routes_path):
    connections = set()
    with open(routes_path, newline="", encoding="utf-8") as f:
        for row in csv.reader(f):
            if row[ROUTE_STOPS] != "0":  # Keep nonstop routes only.
                continue
            a, b = row[ROUTE_SOURCE_ID], row[ROUTE_DEST_ID]
            # Ignore unknown endpoints and flights back to the same airport.
            if a == "\\N" or b == "\\N" or a == b:   
                continue
            # An unordered pair counts both directions and repeated airline routes only once.
            connections.add(frozenset((a, b)))
    return connections


def build_instance(airports_path, routes_path, countries):
    airports = load_airports(airports_path)
    wanted = set(countries)
    in_region = {aid for aid, info in airports.items() if info[3] in wanted}

    # Airports without a direct connection inside the region drop out here.
    neighbours = {}
    for pair in load_connections(routes_path):
        a, b = tuple(pair)
        if a in in_region and b in in_region:
            neighbours.setdefault(a, set()).add(b)
            neighbours.setdefault(b, set()).add(a)

    # Use the same index for a hub, its coverage subset and its display label.
    airport_ids = sorted(neighbours, key=int)
    index = {aid: i for i, aid in enumerate(airport_ids)}

    universe = set(range(len(airport_ids)))
    subsets = []
    labels = []
    for aid in airport_ids:
        # A hub covers itself and each airport one direct flight away.
        reach = {index[aid]} | {index[other] for other in neighbours[aid]}
        subsets.append(reach)
        iata, name, city, _ = airports[aid]
        labels.append(f"{iata} - {name} ({city})")

    return {"universe": universe, "subsets": subsets}, labels


ALGORITHMS = {
    "Brute force":        "brute_force",
    "Branch & Bound 1":   "branch_bound_v1",
    "Branch & Bound 2":   "branch_bound_v2",
    "Greedy":             "greedy",
    "Randomized greedy":  "randomized_greedy",
    "DP bottom-up":       "dp_bottom_up",
    "DP top-down":        "dp_top_down",
    "Local search":       "local_search",
}

EXACT = {"Brute force", "Branch & Bound 1", "Branch & Bound 2",
         "DP bottom-up", "DP top-down"}


def save_results(reports, instance, labels, countries, seed, reference, reference_type):
    """Save one row per algorithm, including unsuccessful runs."""
    from utils import TIMEOUT, MEMORY_LIMIT, DP_LIMIT

    OUT.mkdir(parents=True, exist_ok=True)
    region = "_".join(countries).lower().replace(" ", "_")
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    path = OUT / f"{region}_{stamp}.csv"
    n, m = len(instance["universe"]), len(instance["subsets"])
    rows = []
    for name, report in reports.items():
        size = report["size"]
        ratio = size / reference if size is not None and reference else None
        rows.append(dict(
            region="; ".join(countries), n=n, m=m,
            density=sum(map(len, instance["subsets"])) / (n * m) if n and m else 0,
            algorithm=ALGORITHMS[name], exact=name in EXACT, seed=seed,
            timeout_s=TIMEOUT, memory_limit_mib=MEMORY_LIMIT, dp_limit=DP_LIMIT,
            status=report["status"], cover_size=size, runtime_s=report["time"],
            peak_memory_mib=report["memory"], reference_size=reference,
            reference_type=reference_type, ratio=ratio,
            gap_percent=100 * (size - reference) / reference if ratio is not None else None,
            selected_indices="; ".join(map(str, report["solution"] or [])),
            selected_hubs="; ".join(labels[i] for i in report["solution"] or []),
            error=report["message"],
        ))
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(f"\nResults saved to: {path}", flush=True)


def run_all(instance, labels, seed=42, countries=None):
    """Run every algorithm of ALGORITHMS on the instance and print a table."""
    from utils import run_solver, TIMEOUT, MEMORY_LIMIT, DP_LIMIT

    print(f"{len(instance['universe'])} airports, "
          f"{len(instance['subsets'])} subsets, seed {seed}")
    print(f"Time limit {TIMEOUT:g} s, memory limit {MEMORY_LIMIT:g} MiB, "
          f"bottom-up DP cutoff {DP_LIMIT} elements\n")
    print(f"{'Algorithm':<20} {'Exact':<6} {'Status':<20} {'Hubs':>5} "
          f"{'Time (s)':>9}  Note")

    reports = {}
    # Run every method on the same regional network with the same seed.
    for name, module_name in ALGORITHMS.items():
        report = run_solver(module_name, instance, seed=seed)
        reports[name] = report
        size = "" if report["size"] is None else report["size"]
        seconds = "" if report["time"] is None else f"{report['time']:.3f}"
        exact = "yes" if name in EXACT else "no"
        print(f"{name:<20} {exact:<6} {report['status']:<20} {size:>5} "
              f"{seconds:>9}  {report['message']}", flush=True)

    exact_sizes = [r["size"] for n, r in reports.items()
                   if n in EXACT and r["status"] == "ok" and r["size"] is not None]
    finished = [(r["size"], n) for n, r in reports.items()
                if r["status"] == "ok" and r["size"] is not None]
    if not finished:
        print("\nNo algorithm finished.")
        if countries is not None:
            save_results(reports, instance, labels, countries, seed, None, "unavailable")
        return reports

    best_size, best_name = min(finished)
    if exact_sizes:
        # Do not report an optimum if exact answers disagree or a smaller cover exists.
        if len(set(exact_sizes)) != 1 or best_size < exact_sizes[0]:
            if countries is not None:
                save_results(reports, instance, labels, countries, seed, None, "inconsistent_exact_results")
            raise ValueError("Inconsistent exact results; check the algorithms.")
        reference = exact_sizes[0]
        reference_type = "optimal"
    else:
        # Without an exact result, the smallest observed size is only a comparison point.
        reference = best_size
        reference_type = "best_observed"
        print("\nNo exact algorithm finished: optimum unknown.")

    print(f"\nReference: {reference} hubs ({reference_type})")
    for size, name in sorted(finished):
        gap = 100 * (size - reference) / reference
        print(f"  {name:<20} ratio {size / reference:.3f}, gap {gap:.2f}%")
    print(f"\nBest solution ({best_name}, {best_size} hubs):")
    for i in reports[best_name]["solution"]:
        print(f"   {labels[i]}  -> reaches {len(instance['subsets'][i]) - 1} airports")
    if countries is not None:
        save_results(reports, instance, labels, countries, seed, reference, reference_type)
    return reports


if __name__ == "__main__":
    if len(sys.argv) == 1:
        airports_path, routes_path = DATA / "airports.dat", DATA / "routes.dat"
        experiments = DEFAULT_EXPERIMENTS
    elif len(sys.argv) >= 4:
        airports_path, routes_path = sys.argv[1:3]
        experiments = [sys.argv[3:]]
    else:
        sys.exit(__doc__)

    for number, countries in enumerate(experiments, start=1):
        print(f"\nExperiment {number}/{len(experiments)}: {', '.join(countries)}", flush=True)
        instance, labels = build_instance(airports_path, routes_path, countries)
        if not instance["universe"]:
            print("No connected airports found; skipping this region.", flush=True)
            continue
        run_all(instance, labels, seed=42, countries=countries)

    print(f"\nFinished. Results folder: {OUT}", flush=True)
