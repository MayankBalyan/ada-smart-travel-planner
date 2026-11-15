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


def solve_itinerary(attractions, travel_time_matrix, start_travel_time, time_budget, cost_budget,
                    return_travel_time=None, stats=None,
                    travel_cost_matrix=None, start_travel_cost=None, return_travel_cost=None):
    """
    attractions: list of dicts, each with keys 'name', 'duration' (min),
                 'fee', 'score'
    travel_time_matrix: NxN matrix, travel_time_matrix[i][j] = minutes to
                         travel from attraction i to attraction j
    start_travel_time: list of length N, start_travel_time[i] = minutes
                        from the user's starting point to attraction i
    time_budget: max total minutes available
    cost_budget: max total money available
    return_travel_time: optional list of length N, minutes from attraction i
                        back to the starting point. When given, the
                        itinerary must return to the start within the time
                        budget, and the reported time includes that last leg.
    stats: optional dict; if given, it is filled with 'states_explored'
           (number of reachable (mask, last) DP states)
    travel_cost_matrix / start_travel_cost / return_travel_cost: optional
           money spent on each leg (e.g. auto-rickshaw fares), shaped like
           the matching travel-time arguments. They count against
           cost_budget exactly like entry fees. Omitted = travel is free.

    Returns: (path, (best_score, total_time, total_cost))
             path is a list of attraction indices in visit order.
             Returns ([], (0, 0, 0)) if no attraction is feasible at all.
    """
    n = len(attractions)
    if travel_cost_matrix is None:
        travel_cost_matrix = [[0] * n for _ in range(n)]
    if start_travel_cost is None:
        start_travel_cost = [0] * n

    # dp[(mask, last)] = (score, time, cost)
    dp = {}
    parent = {}

    # Base case: itineraries with exactly one attraction visited
    for i in range(n):
        t = start_travel_time[i] + attractions[i]["duration"]
        c = start_travel_cost[i] + attractions[i]["fee"]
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
                new_cost = c + travel_cost_matrix[last][nxt] + attractions[nxt]["fee"]

                if new_time > time_budget or new_cost > cost_budget:
                    continue

                new_score = score + attractions[nxt]["score"]
                new_mask = mask | (1 << nxt)
                key = (new_mask, nxt)

                existing = dp.get(key)
                # Tie-break equal scores by time, then by cost
                if existing is None or (new_score, -new_time, -new_cost) > (
                    existing[0], -existing[1], -existing[2]
                ):
                    dp[key] = (new_score, new_time, new_cost)
                    parent[key] = (mask, last)

    if stats is not None:
        stats["states_explored"] = len(dp)

    # For a round trip, the final time and cost include getting back to the
    # start, and only states that can still afford that are valid endings
    def final_state(key):
        score, t, c = dp[key]
        if return_travel_time is not None:
            t += return_travel_time[key[1]]
        if return_travel_cost is not None:
            c += return_travel_cost[key[1]]
        return score, t, c

    finals = {k: final_state(k) for k in dp}
    finals = {k: v for k, v in finals.items() if v[1] <= time_budget and v[2] <= cost_budget}

    if not finals:
        return [], (0, 0, 0)

    # Find the best state across ALL masks/last-nodes (not just full masks --
    # the optimal itinerary may not visit every candidate attraction)
    best_key = max(finals, key=lambda k: (finals[k][0], -finals[k][1]))
    best_score, best_time, best_cost = finals[best_key]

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