import random


def solve(instance, seed=42):

    # A local seed lets us reproduce a particular run.
    rng = random.Random(seed)

    universe = instance["universe"]
    subsets = instance["subsets"]

    uncovered = set(universe)

    selected_subsets = []

    # Allow choices that cover at least 80% as many new elements as the best one.
    alpha = 0.80

    while uncovered:

        gains = []

        for i, subset in enumerate(subsets):

            if i in selected_subsets:
                continue

            gain = len(uncovered.intersection(subset))

            # A zero-gain subset would leave the uncovered set unchanged.
            if gain > 0:
                gains.append((i, gain))

        if not gains:
            raise ValueError("No complete cover exists for this instance.")

        max_gain = max(gain for i, gain in gains)

        # Recompute the threshold because the best gain changes after each choice.
        candidates = [
            i for i, gain in gains
            if gain >= alpha * max_gain
        ]

        # Sample uniformly among the candidates that meet the threshold.
        chosen_index = rng.choice(candidates)

        selected_subsets.append(chosen_index)

        uncovered -= subsets[chosen_index]

    return selected_subsets
