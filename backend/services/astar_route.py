"""
A* pathfinding on the road network graph, using Haversine distance as the
heuristic. Given two road nodes, returns the actual sequence of (lat, lon)
points forming the shortest road route between them.

Why A* here and Dijkstra earlier: Dijkstra (Week 3) was used to build the
attraction-to-attraction DISTANCE MATRIX for the DP planner -- there, we
needed all-pairs shortest distances, and Dijkstra's single-source approach
run N times was the natural fit. Here, once the DP has fixed the ORDER of
attractions to visit, we only need ONE specific route per leg (from stop i
to stop i+1) -- A* is the better fit for point-to-point queries because the
heuristic lets it skip exploring nodes that clearly point away from the
goal, which Dijkstra cannot do (it has no notion of "direction" toward a
target).

Heuristic used: Haversine straight-line distance to the goal, converted to
the same units as edge weights (meters). This heuristic is admissible
(never overestimates true road distance, since straight-line distance is
always <= actual road distance) and consistent, which guarantees A* finds
the optimal path.

Usage:
    from astar_route import astar_route
    route_coords, distance_m = astar_route(G, source_node, target_node)
"""

import heapq
from haversine import haversine_distance


def astar_route(G, source_node, target_node, weight="length"):
    """
    Hand-written A* implementation (heapq-based, same style as the
    hand-written Dijkstra) to explicitly demonstrate the algorithm.

    G: networkx graph with node attributes 'y' (lat) and 'x' (lon), and
       edge attribute `weight` (default 'length', in meters) -- this
       matches osmnx's road graph format exactly.
    Returns: (list of node_ids forming the path, total_distance_meters)
             Returns (None, None) if no path exists.
    """

    def heuristic(node_a, node_b):
        lat1, lon1 = G.nodes[node_a]["y"], G.nodes[node_a]["x"]
        lat2, lon2 = G.nodes[node_b]["y"], G.nodes[node_b]["x"]
        # haversine_distance returns km -- convert to meters to match edge weights
        return haversine_distance(lat1, lon1, lat2, lon2) * 1000

    open_set = [(0 + heuristic(source_node, target_node), 0, source_node)]
    g_score = {source_node: 0}
    came_from = {}
    visited = set()

    while open_set:
        f, g, current = heapq.heappop(open_set)

        if current == target_node:
            # Reconstruct path
            path = [current]
            while current in came_from:
                current = came_from[current]
                path.append(current)
            path.reverse()
            return path, g

        if current in visited:
            continue
        visited.add(current)

        for neighbor in G.neighbors(current):
            edge_data = G.get_edge_data(current, neighbor)
            edge_weight = min(d.get(weight, 1) for d in edge_data.values())

            tentative_g = g + edge_weight

            if neighbor not in g_score or tentative_g < g_score[neighbor]:
                g_score[neighbor] = tentative_g
                came_from[neighbor] = current
                f_score = tentative_g + heuristic(neighbor, target_node)
                heapq.heappush(open_set, (f_score, tentative_g, neighbor))

    return None, None  # no path found


def path_to_coords(G, path):
    """Converts a list of node_ids into a list of (lat, lon) tuples for
    plotting on a Leaflet map."""
    return [(G.nodes[n]["y"], G.nodes[n]["x"]) for n in path]


if __name__ == "__main__":
    import os
    import osmnx as ox

    DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "data")
    GRAPHML_PATH = os.path.join(DATA_DIR, "delhi_roads.graphml")

    print("Loading graph...")
    G = ox.load_graphml(GRAPHML_PATH)

    # Quick test: route between two arbitrary nodes in the graph
    nodes = list(G.nodes)
    source, target = nodes[0], nodes[len(nodes) // 2]

    print(f"Finding A* route from node {source} to node {target}...")
    path, distance_m = astar_route(G, source, target)

    if path:
        print(f"Route found: {len(path)} nodes, {distance_m:.0f} meters")
        coords = path_to_coords(G, path)
        print(f"First 3 coordinates: {coords[:3]}")
    else:
        print("No route found between these nodes.")