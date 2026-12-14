from itertools import combinations


def solve(instance, seed=42):
    universe = instance["universe"]
    subsets = instance["subsets"]

    # Stop early if even the union of all subsets misses an element.
    union_of_all = set()
    for subset in subsets:
        union_of_all |= subset
    if not universe <= union_of_all:
        return None

    selected_subsets = None
    m = len(subsets)
    # Trying sizes in order makes the first cover optimal. Size zero handles an empty universe.
    for k in range(m + 1):
        for combo in combinations(range(m), k):
            covered = set()
            for i in combo:
                covered |= subsets[i]
            if universe <= covered:          # every element is covered
                # Return the original indices so the benchmark can verify the cover.
                selected_subsets = list(combo)
                return selected_subsets

    return selected_subsets


if __name__ == "__main__":
    instance = {
        "universe": {0, 1, 2, 3, 4},
        "subsets": [
            {0, 1, 2},   # Subset 0
            {2, 3},      # Subset 1
            {3, 4},      # Subset 2
            {0, 4},      # Subset 3
        ],
    }
    print(solve(instance))  # expected: [0, 2]
