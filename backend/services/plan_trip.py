"""
End-to-end integration: takes user preferences (start location, time
budget, money budget, interests) and produces an optimal itinerary using
your REAL Delhi attractions data + real road network distances.

Pipeline:
  1. Filter attractions by interest category
  2. Dijkstra from the user's start point to every candidate (and back, for
     round trips); drop candidates that can never fit the budget
  3. If there are still too many candidates for bitmask DP, keep the
     MAX_DP_CANDIDATES most promising ones (see prune_candidates)
  4. Convert Week 3's Dijkstra distance matrix (meters) into travel TIME
     (minutes), using an assumed average city speed
  5. Feed everything into bitmask_dp.solve_itinerary()
  6. A* road routes for each leg of the chosen itinerary

The road graph and matrices are loaded ONCE (TripPlanner.__init__) and
reused for every request -- reloading the graph per request was the single
biggest cost in the original version.

The app loads road_graph.npz (made by export_slim_graph.py), which keeps only
node positions and edge lengths, instead of the full osmnx .graphml file.
That cuts memory from ~800 MB to ~180 MB and means osmnx is only needed for
the offline data scripts, not for the web app.

Usage:
    python plan_trip.py
"""

import os
import math
import time
import numpy as np
import pandas as pd
import networkx as nx

from bitmask_dp import solve_itinerary
from astar_route import astar_route, path_to_coords
from haversine import nearest_node_vectorized

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "data")
GRAPH_PATH = os.path.join(DATA_DIR, "road_graph.npz")
SNAPPED_CSV = os.path.join(DATA_DIR, "attractions_snapped.csv")
MATRIX_PATH = os.path.join(DATA_DIR, "distance_matrix.npy")
MATRIX_META_PATH = os.path.join(DATA_DIR, "distance_matrix_ids.csv")

# Assumed average travel speed in Delhi city traffic (km/h) -- used to
# convert Dijkstra's distance-in-meters into an estimated travel time.
# This is a simplifying assumption; mention it explicitly in your report.
AVG_SPEED_KMH = 20

# Bitmask DP is O(2^N * N^2): N=16 solves in well under a second in Python,
# while N=28 (every attraction) would take hours. Above this cap we keep only
# the most promising candidates -- the DP stays exact over the kept set.
MAX_DP_CANDIDATES = 16

# Delhi auto-rickshaw meter fare: a minimum charge covering the first
# AUTO_BASE_KM, then a per-km rate. Check these against the current Delhi
# Transport Department notification -- fares are revised every few years.
AUTO_BASE_FARE = 30      # Rs, covers the first AUTO_BASE_KM
AUTO_BASE_KM = 1.5
AUTO_PER_KM = 11         # Rs per km after that
# Legs shorter than this are assumed to be walked, so they cost nothing
WALK_MAX_KM = 0.5


def meters_to_minutes(meters):
    km = meters / 1000
    hours = km / AVG_SPEED_KMH
    return hours * 60


def auto_fare(meters):
    """Meter fare (Rs, rounded to the rupee) for an auto ride of `meters`."""
    if not math.isfinite(meters):
        return math.inf
    km = meters / 1000
    if km < WALK_MAX_KM:
        return 0
    return round(AUTO_BASE_FARE + max(0.0, km - AUTO_BASE_KM) * AUTO_PER_KM)


def prune_candidates(candidates, start_times, limit):
    """
    Keeps the `limit` candidates with the best "value density": satisfaction
    score per minute spent getting there and visiting. This favours
    attractions that are both highly rated and cheap in time, which are
    exactly the ones an optimal itinerary tends to pick.
    Returns the list of kept row positions (in original order).
    """
    density = [
        candidates.iloc[i]["satisfaction_score"]
        / (candidates.iloc[i]["avg_visit_duration_min"] + start_times[i])
        for i in range(len(candidates))
    ]
    ranked = sorted(range(len(candidates)), key=lambda i: density[i], reverse=True)
    return sorted(ranked[:limit])


def load_road_graph(path):
    """
    Rebuilds the road network from road_graph.npz as a networkx
    MultiDiGraph with the same node attributes ('y' = lat, 'x' = lon) and
    edge attribute ('length' in meters) that osmnx graphs have, so Dijkstra
    and A* work on it unchanged.
    """
    data = np.load(path)
    G = nx.MultiDiGraph()
    G.add_nodes_from(
        (n, {"y": lat, "x": lon})
        for n, lat, lon in zip(data["node_id"].tolist(), data["lat"].tolist(), data["lon"].tolist())
    )
    G.add_edges_from(
        (u, v, {"length": length})
        for u, v, length in zip(data["edge_u"].tolist(), data["edge_v"].tolist(),
                                data["edge_length"].tolist())
    )
    return G, data["node_id"], data["lat"], data["lon"]


class TripPlanner:
    def __init__(self):
        self.G, self.node_ids, self.node_lats, self.node_lons = load_road_graph(GRAPH_PATH)
        self.attractions_df = pd.read_csv(SNAPPED_CSV)
        self.full_matrix = np.load(MATRIX_PATH)
        matrix_meta = pd.read_csv(MATRIX_META_PATH)
        # matrix_meta maps attraction_id -> row/col index in the full distance matrix
        self.id_to_full_index = dict(zip(matrix_meta["attraction_id"], matrix_meta["index"]))

        self.bounds = {
            "south": float(self.node_lats.min()), "north": float(self.node_lats.max()),
            "west": float(self.node_lons.min()), "east": float(self.node_lons.max()),
        }
        self.categories = sorted(self.attractions_df["category"].unique().tolist())

    def in_bounds(self, lat, lon, margin=0.005):
        b = self.bounds
        return (b["south"] - margin <= lat <= b["north"] + margin
                and b["west"] - margin <= lon <= b["east"] + margin)

    def list_attractions(self):
        return [self._attraction_dict(row) for _, row in self.attractions_df.iterrows()]

    @staticmethod
    def _attraction_dict(row):
        return {
            "id": int(row["id"]),
            "name": row["name"],
            "category": row["category"],
            "lat": float(row["lat"]),
            "lon": float(row["lon"]),
            "duration_min": int(row["avg_visit_duration_min"]),
            "fee": float(row["entry_fee"]),
            "score": float(row["satisfaction_score"]),
        }

    def _road_meters_from(self, start_node, node_ids, reverse=False):
        """
        Dijkstra from start_node to every node in node_ids (meters).
        With reverse=True, runs on the reversed graph, which gives distances
        FROM each node back TO start_node (roads can be one-way).
        """
        G = self.G.reverse(copy=False) if reverse else self.G
        lengths = nx.single_source_dijkstra_path_length(G, start_node, weight="length")
        return [lengths.get(n, math.inf) for n in node_ids]

    def plan(self, start_lat, start_lon, time_budget_hours, cost_budget, interests,
             return_to_start=False, auto_fares=True):
        t_request = time.perf_counter()
        time_budget_min = time_budget_hours * 60

        # Step 1: filter candidates by interest
        candidates = self.attractions_df[self.attractions_df["category"].isin(interests)]
        candidates = candidates.reset_index(drop=True)
        stats = {"candidates_matching": len(candidates)}

        # Step 2: road travel times from (and back to) the start point
        start_node, _ = nearest_node_vectorized(start_lat, start_lon, self.node_ids,
                                                self.node_lats, self.node_lons)
        node_ids = candidates["nearest_node_id"].tolist()
        start_meters = self._road_meters_from(start_node, node_ids)
        return_meters = (self._road_meters_from(start_node, node_ids, reverse=True)
                         if return_to_start else [0] * len(candidates))
        start_times = [meters_to_minutes(m) for m in start_meters]
        return_times = [meters_to_minutes(m) for m in return_meters]

        # Fare for a leg (zero when the user isn't paying for autos)
        fare = auto_fare if auto_fares else (lambda meters: 0)
        start_fares = [fare(m) for m in start_meters]
        return_fares = [fare(m) if return_to_start else 0 for m in return_meters]

        # An attraction that can't fit the budget even as the ONLY stop can
        # never be part of any itinerary -- drop it before the DP
        feasible = [
            i for i in range(len(candidates))
            if start_fares[i] + candidates.iloc[i]["entry_fee"] + return_fares[i] <= cost_budget
            and start_times[i] + candidates.iloc[i]["avg_visit_duration_min"]
            + return_times[i] <= time_budget_min
        ]
        stats["candidates_feasible"] = len(feasible)

        # Step 3: cap N so the bitmask DP stays fast
        if len(feasible) > MAX_DP_CANDIDATES:
            kept = prune_candidates(candidates.iloc[feasible].reset_index(drop=True),
                                    [start_times[i] for i in feasible], MAX_DP_CANDIDATES)
            feasible = [feasible[k] for k in kept]
        stats["candidates_used"] = len(feasible)

        candidates = candidates.iloc[feasible].reset_index(drop=True)
        start_times = [start_times[i] for i in feasible]
        return_times = [return_times[i] for i in feasible]
        start_fares = [start_fares[i] for i in feasible]
        return_fares = [return_fares[i] for i in feasible]
        node_ids = candidates["nearest_node_id"].tolist()
        n = len(candidates)

        # Step 4: sub-matrices of travel times (minutes) and fares (Rs) for
        # just these candidates
        full_idx = [self.id_to_full_index[aid] for aid in candidates["id"]]
        meters_matrix = [[self.full_matrix[full_idx[i]][full_idx[j]] for j in range(n)]
                         for i in range(n)]
        travel_time_matrix = [
            [0 if i == j else meters_to_minutes(meters_matrix[i][j]) for j in range(n)]
            for i in range(n)
        ]
        fare_matrix = [
            [0 if i == j else fare(meters_matrix[i][j]) for j in range(n)]
            for i in range(n)
        ]

        attractions_for_dp = [
            {
                "name": row["name"],
                "duration": row["avg_visit_duration_min"],
                "fee": row["entry_fee"],
                "score": row["satisfaction_score"],
            }
            for _, row in candidates.iterrows()
        ]

        # Step 5: solve
        dp_stats = {}
        t_dp = time.perf_counter()
        path, (score, total_time, total_cost) = solve_itinerary(
            attractions_for_dp, travel_time_matrix, start_times,
            time_budget_min, cost_budget,
            return_travel_time=return_times if return_to_start else None,
            stats=dp_stats,
            travel_cost_matrix=fare_matrix,
            start_travel_cost=start_fares,
            return_travel_cost=return_fares if return_to_start else None,
        )
        stats["dp_ms"] = round((time.perf_counter() - t_dp) * 1000, 1)
        stats["states_explored"] = dp_stats.get("states_explored", 0)
        stats["state_space"] = (2 ** n) * n

        if not path:
            stats["total_ms"] = round((time.perf_counter() - t_request) * 1000, 1)
            return {
                "itinerary": [],
                "legs": [],
                "stats": stats,
                "message": self._no_result_message(stats),
            }

        # Step 6: A* road routes for every leg, and a minute-by-minute timeline
        stops = [self._attraction_dict(candidates.iloc[idx]) for idx in path]
        leg_nodes = [start_node] + [node_ids[idx] for idx in path]
        leg_names = ["Start"] + [s["name"] for s in stops]
        if return_to_start:
            leg_nodes.append(start_node)
            leg_names.append("Start")

        legs = []
        clock = 0.0
        for k in range(len(leg_nodes) - 1):
            route_path, distance_m = astar_route(self.G, leg_nodes[k], leg_nodes[k + 1])
            if route_path is None:
                coords = None
                # Shouldn't happen (the DP only uses reachable pairs), but fall
                # back to the matrix distance so the timeline stays consistent
                distance_m = (start_meters[path[0]] if k == 0 else
                              return_meters[path[-1]] if k == len(path) else
                              meters_matrix[path[k - 1]][path[k]])
            else:
                coords = [list(c) for c in path_to_coords(self.G, route_path)]
            drive_min = meters_to_minutes(distance_m)

            legs.append({
                "from": leg_names[k],
                "to": leg_names[k + 1],
                "distance_km": round(distance_m / 1000, 2),
                "drive_min": round(drive_min, 1),
                "fare": fare(distance_m),
                "coords": coords,
            })

            clock += drive_min
            if k < len(stops):
                stops[k]["arrive_min"] = round(clock, 1)
                clock += stops[k]["duration_min"]
                stops[k]["depart_min"] = round(clock, 1)

        stats["total_ms"] = round((time.perf_counter() - t_request) * 1000, 1)
        total_fare = sum(l["fare"] for l in legs)

        return {
            "itinerary": stops,
            "total_score": round(float(score), 2),
            "total_time_min": round(float(total_time), 1),
            "total_cost": round(float(total_cost), 2),  # entry fees + fares
            "total_entry_fees": round(sum(s["fee"] for s in stops), 2),
            "total_fare": total_fare,
            "total_distance_km": round(sum(l["distance_km"] for l in legs), 2),
            "return_to_start": return_to_start,
            "auto_fares": auto_fares,
            "legs": legs,
            "stats": stats,
        }

    @staticmethod
    def _no_result_message(stats):
        if stats["candidates_matching"] == 0:
            return "No attractions match the selected interests."
        return ("No attraction fits within your time and budget from this starting point. "
                "Try more time, a bigger budget, or a closer start.")


if __name__ == "__main__":
    # Example matching the synopsis: start at Lotus Temple, 8 hours, Rs 5000,
    # historical + nature interests
    result = TripPlanner().plan(
        start_lat=28.5535,
        start_lon=77.2588,
        time_budget_hours=8,
        cost_budget=5000,
        interests=["historical", "nature"],
    )

    print("=" * 50)
    if not result["itinerary"]:
        print(result["message"])
    else:
        print("RECOMMENDED ITINERARY:")
        for order, stop in enumerate(result["itinerary"], start=1):
            print(f"  {order}. {stop['name']} (arrive +{stop['arrive_min']:.0f} min, "
                  f"visit {stop['duration_min']} min, fee Rs{stop['fee']:.0f}, "
                  f"score {stop['score']})")
        print(f"\nTotal satisfaction score: {result['total_score']:.1f}")
        print(f"Total time used: {result['total_time_min']:.0f} min")
        print(f"Total cost: Rs {result['total_cost']:.0f} "
              f"(entry Rs {result['total_entry_fees']:.0f} + auto Rs {result['total_fare']})")
    print(f"Stats: {result['stats']}")
    print("=" * 50)
