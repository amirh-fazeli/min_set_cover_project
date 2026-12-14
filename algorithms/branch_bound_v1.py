
from math import ceil


def solve(instance, seed=42):
    universe = set(instance["universe"])
    subsets = [set(s) for s in instance["subsets"]]

    if not universe:
        return []

    # An element missing from every subset makes the instance infeasible.
    if not universe.issubset(set().union(*subsets)):
        return None

    # Try larger subsets first, but keep their original indices for the answer.
    order = sorted(
        range(len(subsets)),
        key=lambda i: len(subsets[i]),
        reverse=True
    )

    # The greedy cover gives us a size to beat before we start branching.
    uncovered = universe.copy()
    best_solution = []

    while uncovered:
        best = max(
            range(len(subsets)),
            key=lambda i: len(subsets[i] & uncovered)
        )

        best_solution.append(best)
        uncovered -= subsets[best]

    best_size = len(best_solution)

    def branch(pos, covered, selected):
        nonlocal best_solution, best_size

        if universe.issubset(covered):
            if len(selected) < best_size:
                best_solution = selected.copy()
                best_size = len(selected)
            return

        if pos == len(order):
            return

        uncovered = universe - covered
        remaining = order[pos:]

        # Check whether the remaining subsets can still cover every missing element.
        possible = set()
        for i in remaining:
            possible.update(subsets[i])

        if not uncovered.issubset(possible):
            return

        # Find the most uncovered elements any remaining subset can add.
        max_cover = max(
            len(subsets[i] & uncovered)
            for i in remaining
        )

        if max_cover == 0:
            return

        # Even at that gain, we need at least this many more subsets.
        lower_bound = ceil(
            len(uncovered) / max_cover
        )

        # A tie cannot improve the smallest cover found so far.
        if len(selected) + lower_bound >= best_size:
            return

        current = order[pos]

        # Take this subset and add its elements to the covered set.
        branch(
            pos + 1,
            covered | subsets[current],
            selected + [current]
        )

        # Also try skipping it, since a smaller cover may leave it out.
        branch(
            pos + 1,
            covered,
            selected
        )

    branch(0, set(), [])

    return best_solution
