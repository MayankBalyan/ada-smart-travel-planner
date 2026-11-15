"""
Haversine formula: calculates great-circle distance between two lat/lon
points on Earth's surface. Written from scratch (not using geopy/osmnx's
built-in version) since this is a named core algorithm in the project.

Usage:
    from haversine import haversine_distance
    dist_km = haversine_distance(lat1, lon1, lat2, lon2)
"""

import math
import numpy as np

EARTH_RADIUS_KM = 6371.0088  # mean Earth radius


def haversine_distance(lat1, lon1, lat2, lon2):
    """
    Returns the great-circle distance in kilometers between two points
    given in decimal degrees.
    """
    # Convert degrees to radians
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    delta_phi = math.radians(lat2 - lat1)
    delta_lambda = math.radians(lon2 - lon1)

    a = (
        math.sin(delta_phi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(delta_lambda / 2) ** 2
    )
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))

    return EARTH_RADIUS_KM * c


def find_nearest_node_haversine(target_lat, target_lon, node_coords):
    """
    Brute-force nearest-node search using Haversine distance.
    node_coords: dict of {node_id: (lat, lon)}
    Returns (nearest_node_id, distance_km).

    This is your OWN Haversine-based node-snapping, separate from
    osmnx's built-in nearest_nodes (which uses scikit-learn's KD-tree).
    Useful to demonstrate the algorithm explicitly, and to cross-check
    that osmnx's snapping gave sensible results.
    """
    best_node = None
    best_dist = float("inf")

    for node_id, (lat, lon) in node_coords.items():
        dist = haversine_distance(target_lat, target_lon, lat, lon)
        if dist < best_dist:
            best_dist = dist
            best_node = node_id

    return best_node, best_dist


def nearest_node_vectorized(target_lat, target_lon, node_ids, node_lats, node_lons):
    """
    Same search as find_nearest_node_haversine, but runs the Haversine
    formula on every node at once using numpy arrays. It is still O(V)
    work, but numpy does the loop in C, so checking all ~42,000 road nodes
    takes a few milliseconds. The web app uses this to snap the user's
    starting point to the road network.
    Returns (nearest_node_id, distance_km).
    """
    phi1 = np.radians(target_lat)
    phi2 = np.radians(node_lats)
    delta_phi = np.radians(node_lats - target_lat)
    delta_lambda = np.radians(node_lons - target_lon)

    a = (
        np.sin(delta_phi / 2) ** 2
        + np.cos(phi1) * np.cos(phi2) * np.sin(delta_lambda / 2) ** 2
    )
    dist_km = EARTH_RADIUS_KM * 2 * np.arctan2(np.sqrt(a), np.sqrt(1 - a))

    best = int(np.argmin(dist_km))
    return int(node_ids[best]), float(dist_km[best])


if __name__ == "__main__":
    # Quick sanity check: Lotus Temple to India Gate is a well-known distance
    # (roughly 8-9 km straight-line / as-the-crow-flies)
    lotus_temple = (28.5535, 77.2588)
    india_gate = (28.6129, 77.2295)

    dist = haversine_distance(*lotus_temple, *india_gate)
    print(f"Lotus Temple -> India Gate (straight-line): {dist:.2f} km")
    print("Expected: roughly 7-9 km. If this looks wildly different, check your coordinates.")