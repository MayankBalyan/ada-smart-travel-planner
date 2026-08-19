"""
Validates bitmask_dp.py by comparing its output against a brute-force
solution (tries every possible subset and ordering) on small test cases.

This is important evidence for your report: it PROVES your DP is correct,
not just "runs without crashing".

Usage:
    python test_bitmask_dp.py
"""

import itertools
import random
from bitmask_dp import solve_itinerary


def brute_force_itinerary(attractions, travel_time_matrix, start_travel_time, time_budget, cost_budget):
    """
    Tries every subset and every permutation (ordering) of that subset.
    Only feasible for very small N (<=8) since it's factorial time.
    """
    n = len(attractions)
    best_score = -1
    best_path = []
    best_stats = (0, 0, 0)

    indices = list(range(n))

    for r in range(1, n + 1):
        for subset in itertools.combinations(indices, r):
            for perm in itertools.permutations(subset):
                time = start_travel_time[perm[0]] + attractions[perm[0]]["duration"]
                cost = attractions[perm[0]]["fee"]
                score = attractions[perm[0]]["score"]
                feasible = True

                for k in range(1, len(perm)):
                    prev, cur = perm[k - 1], perm[k]
                    time += travel_time_matrix[prev][cur] + attractions[cur]["duration"]
                    cost += attractions[cur]["fee"]
                    score += attractions[cur]["score"]

                if time > time_budget or cost > cost_budget:
                    continue

                if score > best_score:
                    best_score = score
                    best_path = list(perm)
                    best_stats = (score, time, cost)

    return best_path, best_stats


def random_test_case(n):
    attractions = [
        {
            "name": f"Attr{i}",
            "duration": random.randint(20, 90),
            "fee": random.choice([0, 20, 30, 50]),
            "score": round(random.uniform(3.5, 5.0), 1),
        }
        for i in range(n)
    ]
    travel_time_matrix = [[0] * n for _ in range(n)]
    for i in range(n):
        for j in range(n):
            if i != j:
                travel_time_matrix[i][j] = random.randint(10, 45)
    start_travel_time = [random.randint(5, 30) for _ in range(n)]
    return attractions, travel_time_matrix, start_travel_time


def run_validation(num_tests=20, n=6, time_budget=240, cost_budget=100):
    print(f"Running {num_tests} random test cases with N={n} attractions...\n")
    all_passed = True

    for test_num in range(1, num_tests + 1):
        attractions, travel_time_matrix, start_travel_time = random_test_case(n)

        dp_path, dp_stats = solve_itinerary(
            attractions, travel_time_matrix, start_travel_time, time_budget, cost_budget
        )
        bf_path, bf_stats = brute_force_itinerary(
            attractions, travel_time_matrix, start_travel_time, time_budget, cost_budget
        )

        # We compare SCORE (there can be multiple optimal paths with the
        # same score but different orderings, so path itself may differ)
        dp_score = dp_stats[0]
        bf_score = bf_stats[0]

        status = "PASS" if abs(dp_score - bf_score) < 1e-6 else "FAIL"
        if status == "FAIL":
            all_passed = False

        print(f"Test {test_num}: DP score={dp_score:.1f}, Brute-force score={bf_score:.1f} -> {status}")

        if status == "FAIL":
            print(f"  DP path: {dp_path}, stats: {dp_stats}")
            print(f"  BF path: {bf_path}, stats: {bf_stats}")

    print()
    if all_passed:
        print(f"ALL {num_tests} TESTS PASSED. Bitmask DP is verified correct against brute force.")
    else:
        print("SOME TESTS FAILED. Check the DP logic above.")


if __name__ == "__main__":
    run_validation(num_tests=20, n=6, time_budget=240, cost_budget=100)