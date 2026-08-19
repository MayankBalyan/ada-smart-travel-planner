"""
Bitmask Dynamic Programming itinerary optimizer.

Given a set of candidate attractions (already filtered by user interest),
finds the subset and VISIT ORDER that maximizes total satisfaction score,
subject to a total time budget and total cost budget.

This is a variant of the classic "Orienteering Problem" (score-maximizing
TSP path under a budget constraint), solved with bitmask DP.

State: dp[mask][last] = best (score, time, cost) achievable by visiting
exactly the attractions in `mask`, ending at attraction `last`.

Complexity: O(2^N * N^2) time, O(2^N * N) space.
IMPORTANT: N must be kept small (<=18) or this becomes too slow/memory-heavy.
In the full app, pre-filter attractions by interest category to get N down
to a manageable size before calling this.

Simplification note (mention this in your report): for a given (mask, last)
we keep only the single best (score, time, cost) combination rather than
the full Pareto frontier of all non-dominated (time, cost) trade-offs. This
keeps the DP simple and fast, at the cost of potentially missing an
itinerary that has slightly worse score but meaningfully better time/cost.
For a student project this is a reasonable, well-justified simplification.

Usage:
    from bitmask_dp import solve_itinerary
    path, (score, time, cost) = solve_itinerary(
        attractions, travel_time_matrix, start_travel_time,
        time_budget_min, cost_budget
    )
"""


def solve_itinerary(attractions, travel_time_matrix, start_travel_time, time_budget, cost_budget):
    """
    attractions: list of dicts, each with keys 'name', 'duration' (min),
                 'fee', 'score'
    travel_time_matrix: NxN matrix, travel_time_matrix[i][j] = minutes to
                         travel from attraction i to attraction j
    start_travel_time: list of length N, start_travel_time[i] = minutes
                        from the user's starting point to attraction i
    time_budget: max total minutes available
    cost_budget: max total money available

    Returns: (path, (best_score, total_time, total_cost))
             path is a list of attraction indices in visit order.
             Returns ([], (0, 0, 0)) if no attraction is feasible at all.
    """
    n = len(attractions)

    # dp[(mask, last)] = (score, time, cost)
    dp = {}
    parent = {}

    # Base case: itineraries with exactly one attraction visited
    for i in range(n):
        t = start_travel_time[i] + attractions[i]["duration"]
        c = attractions[i]["fee"]
        if t <= time_budget and c <= cost_budget:
            mask = 1 << i
            dp[(mask, i)] = (attractions[i]["score"], t, c)
            parent[(mask, i)] = None

    # Iterate over all masks in increasing numeric order so that when we
    # process `mask`, all smaller sub-masks have already been processed
    for mask in range(1, 1 << n):
        for last in range(n):
            if not (mask & (1 << last)):
                continue
            state = dp.get((mask, last))
            if state is None:
                continue
            score, t, c = state

            for nxt in range(n):
                if mask & (1 << nxt):  # already visited
                    continue

                new_time = t + travel_time_matrix[last][nxt] + attractions[nxt]["duration"]
                new_cost = c + attractions[nxt]["fee"]

                if new_time > time_budget or new_cost > cost_budget:
                    continue

                new_score = score + attractions[nxt]["score"]
                new_mask = mask | (1 << nxt)
                key = (new_mask, nxt)

                existing = dp.get(key)
                if existing is None or new_score > existing[0] or (
                    new_score == existing[0] and new_time < existing[1]
                ):
                    dp[key] = (new_score, new_time, new_cost)
                    parent[key] = (mask, last)

    if not dp:
        return [], (0, 0, 0)

    # Find the best state across ALL masks/last-nodes (not just full masks --
    # the optimal itinerary may not visit every candidate attraction)
    best_key = max(dp, key=lambda k: (dp[k][0], -dp[k][1]))
    best_score, best_time, best_cost = dp[best_key]

    # Reconstruct path by following parent pointers backward
    path = []
    key = best_key
    while key is not None:
        mask, last = key
        path.append(last)
        key = parent[key]
    path.reverse()

    return path, (best_score, best_time, best_cost)


if __name__ == "__main__":
    # Small manual example to sanity-check the function runs correctly
    attractions = [
        {"name": "A", "duration": 60, "fee": 0, "score": 4.5},
        {"name": "B", "duration": 45, "fee": 30, "score": 4.6},
        {"name": "C", "duration": 90, "fee": 35, "score": 4.4},
        {"name": "D", "duration": 30, "fee": 0, "score": 4.2},
    ]
    # Symmetric dummy travel times (minutes) between the 4 attractions
    travel_time_matrix = [
        [0, 20, 35, 15],
        [20, 0, 25, 30],
        [35, 25, 0, 40],
        [15, 30, 40, 0],
    ]
    start_travel_time = [10, 15, 25, 20]  # from user's start point

    path, (score, time, cost) = solve_itinerary(
        attractions, travel_time_matrix, start_travel_time,
        time_budget=240, cost_budget=100
    )

    print("Optimal itinerary (indices):", path)
    print("Names:", [attractions[i]["name"] for i in path])
    print(f"Total score: {score}, total time: {time} min, total cost: Rs {cost}")