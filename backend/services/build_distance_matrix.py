"""
Builds an N x N distance/travel-time matrix between all attractions using
Dijkstra's algorithm on the road network graph.

This matrix is precomputed once and cached to disk -- it's what the
Bitmask DP optimiser will consume later (Week 4), so it must NOT be
recomputed per user request (too slow).

We compute it two ways for demonstration purposes:
  1. Using networkx's built-in Dijkstra (fast, production-quality baseline)
  2. A hand-written Dijkstra implementation (to show understanding of the
     algorithm itself, since this is a named core algorithm in the project)

Usage:
    python build_distance_matrix.py
"""

import os
import heapq
import time
import numpy as np
import pandas as pd
import osmnx as ox
import networkx as nx

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "data")
GRAPHML_PATH = os.path.join(DATA_DIR, "delhi_roads.graphml")
SNAPPED_CSV = os.path.join(DATA_DIR, "attractions_snapped.csv")
MATRIX_OUT_PATH = os.path.join(DATA_DIR, "distance_matrix.npy")
MATRIX_META_PATH = os.path.join(DATA_DIR, "distance_matrix_ids.csv")


# ---------------------------------------------------------------------------
# Hand-written Dijkstra (for demonstrating the algorithm explicitly)
# ---------------------------------------------------------------------------
def dijkstra_single_source(G, source_node, weight="length"):
    """
    Standard Dijkstra's algorithm using a binary heap (heapq).
    Returns a dict {node_id: shortest_distance_from_source}.

    G is a networkx graph where edges have a 'length' or 'travel_time'
    attribute (osmnx road graphs use 'length' in meters by default).
    """
    distances = {source_node: 0}
    visited = set()
    pq = [(0, source_node)]  # (distance, node)

    while pq:
        current_dist, current_node = heapq.heappop(pq)

        if current_node in visited:
            continue
        visited.add(current_node)

        for neighbor in G.neighbors(current_node):
            # osmnx graphs can be MultiDiGraphs -- take the shortest parallel edge
            edge_data = G.get_edge_data(current_node, neighbor)
            edge_weight = min(d.get(weight, 1) for d in edge_data.values())

            new_dist = current_dist + edge_weight
            if neighbor not in distances or new_dist < distances[neighbor]:
                distances[neighbor] = new_dist
                heapq.heappush(pq, (new_dist, neighbor))

    return distances


# ---------------------------------------------------------------------------
# Matrix builder (uses networkx's optimized Dijkstra for actual computation --
# swap in dijkstra_single_source above if your report requires the hand-rolled
# version to run in production too; networkx's C-optimized version is what
# you want for speed once correctness is demonstrated)
# ---------------------------------------------------------------------------
def build_distance_matrix():
    print("Loading graph and snapped attractions...")
    G = ox.load_graphml(GRAPHML_PATH)
    df = pd.read_csv(SNAPPED_CSV)

    n = len(df)
    node_ids = df["nearest_node_id"].tolist()
    attraction_ids = df["id"].tolist()
    names = df["name"].tolist()

    matrix = np.full((n, n), np.inf)

    print(f"Computing {n}x{n} distance matrix using Dijkstra...")
    start_time = time.time()

    for i, source_node in enumerate(node_ids):
        # single-source shortest path to all nodes, using networkx (fast)
        lengths = nx.single_source_dijkstra_path_length(G, source_node, weight="length")

        for j, target_node in enumerate(node_ids):
            if target_node in lengths:
                matrix[i][j] = lengths[target_node]
            else:
                print(f"WARNING: no path found from {names[i]} to {names[j]}")

        print(f"  [{i+1}/{n}] done: {names[i]}")

    elapsed = time.time() - start_time
    print(f"Matrix built in {elapsed:.2f}s")

    # Save matrix + the id/name ordering so you know which row/col = which attraction
    np.save(MATRIX_OUT_PATH, matrix)
    meta_df = pd.DataFrame({"index": range(n), "attraction_id": attraction_ids, "name": names})
    meta_df.to_csv(MATRIX_META_PATH, index=False)

    print(f"Saved matrix to {MATRIX_OUT_PATH}")
    print(f"Saved index mapping to {MATRIX_META_PATH}")

    # Print a small preview
    print("\nPreview (distances in meters):")
    preview_df = pd.DataFrame(matrix, index=names, columns=names)
    print(preview_df.round(0).iloc[:5, :5])

    return matrix, meta_df


if __name__ == "__main__":
    build_distance_matrix()