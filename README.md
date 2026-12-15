# Minimum Set Cover

Given a universe of elements and a collection of subsets, find the smallest number of subsets whose union covers the universe. Every subset has the same cost.

This project compares eight Python solvers on 120 generated instances and 15 OR-Library benchmarks. It also applies set cover to airport hub selection across five regions. See the [project report](report.pdf) for the experimental results.

## Installation

Use Python 3.10 or later. Clone the repository or download and extract the ZIP from GitHub.

```bash
git clone https://github.com/amirh-fazeli/min_set_cover_project.git
cd min_set_cover_project
```

Open a terminal in the project root, the folder containing `benchmark_existing.py`. Create and activate a virtual environment using the commands for your system.

**Windows PowerShell**

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
```

**macOS or Linux**

```bash
python3 -m venv .venv
source .venv/bin/activate
```

Install the dependency used by the web interface and benchmark scripts.

```bash
python -m pip install psutil
```

Run the remaining commands from the project root with the environment active. If you open a new terminal, repeat the activation step.

## Run the web interface

```bash
python ui/server.py
```

Coverlab opens in your browser at [http://127.0.0.1:8765](http://127.0.0.1:8765). Keep the terminal open while using the app. Press **Ctrl+C** to stop the server. If the port is busy, run `python ui/server.py --port 8766`.

### Try the built-in example

1. Choose **Manual input** and click **Load example**.
2. Select **Greedy** and click **Run algorithm**. The solver selects S1, S2 and S3.
3. Keep the same input and run **Brute force**. It finds the minimum cover of two sets, S2 and S3.
4. Compare cover size, runtime and peak memory in **Run comparison**. Use **Export JSON** to save the solution.

The coverage matrix shows why Greedy uses an extra set. S2 covers 1, 2, 5 and 7, while S3 covers 3, 4, 6 and 8. Together they cover all eight elements, so S1 is redundant.

For your own instance, enter the universe size and one subset per line. Separate elements with commas or spaces. Include 0 for zero-based numbering. You can also use **Upload file** with a JSON instance from [datasets/artificial](datasets/artificial) or a unit-cost text instance from [datasets/existing](datasets/existing).

## Algorithms

The [algorithms](algorithms) folder contains five exact methods and three heuristics.

| Method | Approach |
| --- | --- |
| Brute force | Tests combinations in increasing order of size. |
| Branch and bound V1 | Includes or excludes each subset in a fixed order and prunes branches using a coverage bound. |
| Branch and bound V2 | Branches on the element with the fewest options and uses forced choices, dominance and a packing bound. |
| Bottom-up dynamic programming | Computes the minimum cost of reaching each coverage mask. |
| Top-down dynamic programming | Recursively solves and caches reachable coverage states. |
| Greedy | Selects the subset covering the most uncovered elements. |
| Randomized greedy | Samples from subsets with at least 80% of the best current gain. |
| Local search | Improves a greedy cover through deletions, exchanges and repairs. |

A completed exact search proves the minimum cover size. A heuristic can match the best observed result without proving optimality. Check the reference type when interpreting a 0% gap.

## Reproduce the figures and tables

The [analysis notebook](benchmark_analysis.ipynb) can use the saved results without rerunning the benchmarks. Install the analysis packages, then open a copy of the notebook inside `results/` so it can find the data beside it.

```bash
python -m pip install jupyterlab numpy pandas matplotlib
python -c "import shutil; shutil.copy('benchmark_analysis.ipynb', 'results/')"
python -m jupyter lab results/benchmark_analysis.ipynb
```

In JupyterLab, choose **Kernel → Restart Kernel and Run All Cells**. The notebook writes PDF and PNG figures and CSV tables to `results/report_outputs/`. The copy command replaces any previous notebook copy in `results/`, so run it only once if you plan to edit that copy.

## Run new experiments

The input files are included. Run each command separately. Full benchmarks can take several hours.

| Command | Experiment | Output folder |
| --- | --- | --- |
| `python benchmark_artificial.py` | 120 generated instances | `results/results_artificial_simple/` |
| `python benchmark_existing.py` | 15 existing instances from CLR, CYC and E | `results/results_existing_simple/` |
| `python real_world_flights.py` | Five regional airport networks | `results/results_real_world/` |

The first two scripts write individual runs to `raw_results.csv`, aggregated results to `summary.csv` and system settings to `environment.json`. If a raw results file already exists, the script stops. Rename the previous output folder before repeating the experiment.

The notebook reads `results_artificial/` and `results_existing/` by default. To analyze new runs, change `Path('results_'+mode)` in its first code cell to `Path('results_'+mode+'_simple')` after both runs finish.

### Benchmark settings

- Each run has a 30-second timeout and a 512 MiB memory limit.
- Bottom-up dynamic programming is skipped for universes with more than 20 elements.
- The two benchmark scripts run deterministic methods five times per instance. Randomized greedy and local search run 20 times with seeds 42 through 61.

To regenerate the artificial instances, run `python artificial_dataset.py`. This rewrites the generated JSON files and `manifest.csv` in `datasets/artificial/`.

### Airport hub selection

Each candidate hub covers itself and airports connected to it by a nonstop route. The default script uses the included [OpenFlights](https://github.com/jpatokal/openflights) data. To run only Denmark, use the following command.

```bash
python real_world_flights.py datasets/real_world/airports.dat datasets/real_world/routes.dat Denmark
```

Use quotes for country names with spaces, such as `"United States"`. Each run adds a timestamped CSV to `results/results_real_world/`. The notebook reads every CSV in that folder, so keep additional runs separate when reproducing the original airport tables.
