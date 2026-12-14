def solve(instance, seed=42):

    universe = instance["universe"]
    subsets = instance["subsets"]

    # Work on a copy so the benchmark can validate against the original universe.
    uncovered = set(universe)

    selected_subsets = []

    while uncovered:

        best_index = None
        best_gain = 0

        for i, subset in enumerate(subsets):

            if i in selected_subsets:
                continue

            # Only elements still missing from the cover contribute to the gain.
            new_elements = uncovered.intersection(subset)
            gain = len(new_elements)

            # Using > keeps the first subset in input order when gains tie.
            if gain > best_gain:
                best_gain = gain
                best_index = i

        # If every gain is zero, the remaining elements cannot be covered.
        if best_index is None:
            raise ValueError("No complete cover exists for this instance.")

        # Save the index and remove its contribution before the next round.
        selected_subsets.append(best_index)

        uncovered -= subsets[best_index]

    return selected_subsets
