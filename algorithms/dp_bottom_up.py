
def solve(instance, seed=42):

    universe = instance["universe"]
    subsets = instance["subsets"]

    # Give each element a bit position, even if its original label is not consecutive.
    elements = sorted(universe)

    position = {
        element: i
        for i, element in enumerate(elements)
    }

    n = len(elements)
    # All n bits are set when every element is covered.
    full = (1 << n) - 1

    masks = []

    for subset in subsets:
        mask = 0

        for element in subset:
            mask |= 1 << position[element]

        masks.append(mask)

    INF = float("inf")
    n_states = 1 << n

    # dp[mask] is the fewest subsets needed to reach this coverage pattern.
    dp = [INF] * n_states

    parent_set = [-1] * n_states
    parent_mask = [-1] * n_states

    # The empty selection covers nothing and costs zero.
    dp[0] = 0

    # Adding new bits always increases the mask, so predecessors are processed first.
    for mask in range(n_states):

        if dp[mask] == INF:
            continue

        for i, subset_mask in enumerate(masks):

            # Bitwise OR adds the elements covered by subset i.
            new_mask = mask | subset_mask

            if dp[mask] + 1 < dp[new_mask]:

                dp[new_mask] = dp[mask] + 1

                # Save the previous state and the choice that improved the cost.
                parent_set[new_mask] = i
                parent_mask[new_mask] = mask

    if dp[full] == INF:
        raise ValueError("No feasible cover")

    # Trace the choices backwards from full coverage to the empty mask.
    answer = []
    current = full

    while current != 0:

        answer.append(parent_set[current])
        current = parent_mask[current]

    answer.reverse()

    return answer
