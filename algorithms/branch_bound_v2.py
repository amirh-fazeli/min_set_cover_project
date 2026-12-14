
from math import ceil


def solve(instance, seed=42):
    universe = set(instance["universe"])
    subsets = [set(s) for s in instance["subsets"]]

    if not universe:
        return []

    if not universe.issubset(set().union(*subsets)):
        return None

    # Start with a valid greedy cover so we can prune from the first node.
    uncovered = universe.copy()
    best_solution = []

    while uncovered:
        i = max(
            range(len(subsets)),
            key=lambda j: len(subsets[j] & uncovered)
        )
        best_solution.append(i)
        uncovered -= subsets[i]

    best_size = len(best_solution)

    def search(uncovered, available, selected):
        nonlocal best_solution, best_size

        if not uncovered:
            if len(selected) < best_size:
                best_solution = selected.copy()
                best_size = len(selected)
            return

        if len(selected) >= best_size:
            return

        # Only the uncovered part of each subset matters at this node.
        useful = sorted(
            (
                (i, subsets[i] & uncovered)
                for i in available
                if subsets[i] & uncovered
            ),
            key=lambda pair: (-len(pair[1]), pair[0])
        )

        reduced = {}

        # A larger retained subset can replace a contained one at the same cost.
        for i, coverage in useful:
            if not any(
                coverage <= kept
                for kept in reduced.values()
            ):
                reduced[i] = coverage

        possible = set().union(*reduced.values())

        if not uncovered.issubset(possible):
            return

        # List the remaining choices for each uncovered element.
        covering = {
            e: [
                i for i, coverage in reduced.items()
                if e in coverage
            ]
            for e in uncovered
        }

        if any(not options for options in covering.values()):
            return

        # If an element has only one choice left, that subset must be taken.
        forced = next(
            (
                options[0]
                for options in covering.values()
                if len(options) == 1
            ),
            None
        )

        if forced is not None:
            return search(
                uncovered - reduced[forced],
                set(reduced) - {forced},
                selected + [forced]
            )

        # Divide the remaining work by the largest possible gain and round up.
        max_gain = max(len(s) for s in reduced.values())
        lb_coverage = ceil(len(uncovered) / max_gain)

        # Elements with disjoint lists of choices need separate subsets.
        packed_choices = set()
        lb_packing = 0

        for _, options in sorted(
            covering.items(),
            key=lambda pair: len(pair[1])
        ):
            option_set = set(options)

            if packed_choices.isdisjoint(option_set):
                packed_choices.update(option_set)
                lb_packing += 1

        # Both bounds apply to the same choices, so adding them could count twice.
        lower_bound = max(lb_coverage, lb_packing)

        if len(selected) + lower_bound >= best_size:
            return

        # Branch on the element with the fewest options to limit the number of branches.
        element = min(
            uncovered,
            key=lambda e: len(covering[e])
        )

        # Try the highest gain first, breaking ties by the original index.
        choices = sorted(
            covering[element],
            key=lambda i: (-len(reduced[i]), i)
        )

        for i in choices:
            search(
                uncovered - reduced[i],
                set(reduced) - {i},
                selected + [i]
            )

    search(universe, set(range(len(subsets))), [])

    return best_solution
