"""
End-to-end integration: takes user preferences (start location, time
budget, money budget, interests) and produces an optimal itinerary using
your REAL Delhi attractions data + real road network distances.

Pipeline:
  1. Filter attractions by interest category (keeps N small for the DP)
  2. Convert Week 3's Dijkstra distance matrix (meters) into travel TIME
     (minutes), using an assumed average city speed
  3. Compute travel time from the user's start point to each candidate
     attraction (via Dijkstra on the road graph)
  4. Feed everything into bitmask_dp.solve_itinerary()
  5. Print the resulting itinerary

Usage:
    python plan_trip.py
"""

import os
import numpy as np
import pandas as pd
import osmnx as ox
import networkx as nx

from bitmask_dp import solve_itinerary
from haversine import find_nearest_node_haversine
from astar_route import astar_route, path_to_coords

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "data")
GRAPHML_PATH = os.path.join(DATA_DIR, "delhi_roads.graphml")
SNAPPED_CSV = os.path.join(DATA_DIR, "attractions_snapped.csv")
MATRIX_PATH = os.path.join(DATA_DIR, "distance_matrix.npy")
MATRIX_META_PATH = os.path.join(DATA_DIR, "distance_matrix_ids.csv")

# Assumed average travel speed in Delhi city traffic (km/h) -- used to
# convert Dijkstra's distance-in-meters into an estimated travel time.
# This is a simplifying assumption; mention it explicitly in your report.
AVG_SPEED_KMH = 20


def meters_to_minutes(meters):
    km = meters / 1000
    hours = km / AVG_SPEED_KMH
    return hours * 60


def load_data():
    G = ox.load_graphml(GRAPHML_PATH)
    attractions_df = pd.read_csv(SNAPPED_CSV)
    distance_matrix = np.load(MATRIX_PATH)
    matrix_meta = pd.read_csv(MATRIX_META_PATH)
    return G, attractions_df, distance_matrix, matrix_meta


def filter_by_interests(attractions_df, interests):
    """interests: list of category strings, e.g. ['historical', 'nature']"""
    filtered = attractions_df[attractions_df["category"].isin(interests)].copy()
    return filtered.reset_index(drop=True)


def get_start_travel_times(G, start_lat, start_lon, candidate_node_ids):
    """
    Snaps the user's starting point to the road graph, then computes
    Dijkstra shortest-path distance (meters) from there to every
    candidate attraction's node. Returns list of times in minutes.
    """
    # Snap start point using osmnx's nearest_nodes (fast, KD-tree based)
    start_node = ox.distance.nearest_nodes(G, X=start_lon, Y=start_lat)

    lengths = nx.single_source_dijkstra_path_length(G, start_node, weight="length")

    start_times_min = []
    for node_id in candidate_node_ids:
        if node_id in lengths:
            start_times_min.append(meters_to_minutes(lengths[node_id]))
        else:
            # No path found -- treat as unreachable (very large time)
            start_times_min.append(float("inf"))

    return start_times_min


def plan_trip(start_lat, start_lon, time_budget_hours, cost_budget, interests):
    print(f"Planning trip: start=({start_lat},{start_lon}), "
          f"time_budget={time_budget_hours}h, cost_budget=Rs{cost_budget}, "
          f"interests={interests}")

    G, attractions_df, full_matrix, matrix_meta = load_data()

    # Step 1: filter candidates by interest
    candidates = filter_by_interests(attractions_df, interests)
    if len(candidates) == 0:
        print("No attractions match the given interests.")
        return

    if len(candidates) > 18:
        print(f"WARNING: {len(candidates)} candidates is a lot for bitmask DP "
              f"(2^{len(candidates)} states). Consider tightening interest filter.")

    print(f"Candidates after interest filter: {list(candidates['name'])}")

    # Step 2: build the sub-matrix of travel times (minutes) for just these candidates
    # matrix_meta maps attraction_id -> row/col index in the full distance matrix
    id_to_full_index = dict(zip(matrix_meta["attraction_id"], matrix_meta["index"]))
    candidate_full_indices = [id_to_full_index[aid] for aid in candidates["id"]]

    n = len(candidates)
    travel_time_matrix = [[0] * n for _ in range(n)]
    for i in range(n):
        for j in range(n):
            if i != j:
                meters = full_matrix[candidate_full_indices[i]][candidate_full_indices[j]]
                travel_time_matrix[i][j] = meters_to_minutes(meters)

    # Step 3: travel time from user's start point to each candidate
    candidate_node_ids = candidates["nearest_node_id"].tolist()
    start_travel_time = get_start_travel_times(G, start_lat, start_lon, candidate_node_ids)

    # Step 4: build attraction dicts for the DP function
    attractions_for_dp = [
        {
            "name": row["name"],
            "duration": row["avg_visit_duration_min"],
            "fee": row["entry_fee"],
            "score": row["satisfaction_score"],
        }
        for _, row in candidates.iterrows()
    ]

    time_budget_min = time_budget_hours * 60

    # Step 5: solve
    path, (score, total_time, total_cost) = solve_itinerary(
        attractions_for_dp, travel_time_matrix, start_travel_time,
        time_budget_min, cost_budget
    )

    # Step 6: print results
    print("\n" + "=" * 50)
    if not path:
        print("No feasible itinerary found within the given time/budget.")
    else:
        print("RECOMMENDED ITINERARY:")
        for order, idx in enumerate(path, start=1):
            print(f"  {order}. {attractions_for_dp[idx]['name']} "
                  f"(visit {attractions_for_dp[idx]['duration']} min, "
                  f"fee Rs{attractions_for_dp[idx]['fee']}, "
                  f"score {attractions_for_dp[idx]['score']})")
        print(f"\nTotal satisfaction score: {score:.1f}")
        print(f"Total time used: {total_time:.0f} min ({total_time/60:.1f} hours) "
              f"of {time_budget_hours}h budget")
        print(f"Total cost: Rs {total_cost:.0f} of Rs{cost_budget} budget")
    print("=" * 50)

    # Step 7: compute actual road routes (A*) between consecutive stops
    routes = []
    if path and len(path) > 0:
        print("\nComputing road-level routes (A*) between stops...")

        # Get the start node (already computed inside get_start_travel_times,
        # but we recompute here to keep this step self-contained)
        start_node = ox.distance.nearest_nodes(G, X=start_lon, Y=start_lat)

        stop_node_ids = [candidate_node_ids[idx] for idx in path]
        leg_nodes = [start_node] + stop_node_ids  # start -> stop1 -> stop2 -> ...

        for leg_num in range(len(leg_nodes) - 1):
            source_node = leg_nodes[leg_num]
            target_node = leg_nodes[leg_num + 1]

            route_path, distance_m = astar_route(G, source_node, target_node)

            if route_path is None:
                print(f"  Leg {leg_num + 1}: NO ROUTE FOUND (source={source_node}, target={target_node})")
                routes.append(None)
                continue

            coords = path_to_coords(G, route_path)
            routes.append(coords)

            source_name = "Start" if leg_num == 0 else attractions_for_dp[path[leg_num - 1]]["name"]
            target_name = attractions_for_dp[path[leg_num]]["name"]
            print(f"  Leg {leg_num + 1}: {source_name} -> {target_name}: "
                  f"{distance_m:.0f}m, {len(coords)} route points")

    return path, (score, total_time, total_cost), routes


if __name__ == "__main__":
    # Example matching the synopsis: start at Lotus Temple, 8 hours, Rs 5000,
    # historical + nature interests
    plan_trip(
        start_lat=28.5535,
        start_lon=77.2588,
        time_budget_hours=8,
        cost_budget=5000,
        interests=["historical", "nature"],
    )