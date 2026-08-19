"""
Sanity check for Week 1: verifies that each attraction's snapped road node
(from snap_attractions.py) is actually close to the attraction's real
coordinates. If any snap distance is unexpectedly large (e.g. >1 km), it
usually means that attraction falls outside your road graph's bounding box,
or there's a coordinate error in attractions.csv.

Usage:
    python validate_snapping.py
"""

import os
import pandas as pd
import osmnx as ox
from haversine import haversine_distance

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "data")
GRAPHML_PATH = os.path.join(DATA_DIR, "delhi_roads.graphml")
SNAPPED_CSV = os.path.join(DATA_DIR, "attractions_snapped.csv")

# Flag anything snapped farther than this as suspicious
WARNING_THRESHOLD_KM = 1.0


def validate():
    print("Loading graph and snapped attractions...")
    G = ox.load_graphml(GRAPHML_PATH)
    df = pd.read_csv(SNAPPED_CSV)

    print(f"{'Name':<25} {'Snap distance (km)':<20} {'Status'}")
    print("-" * 60)

    issues = []
    for _, row in df.iterrows():
        node_id = row["nearest_node_id"]
        node_data = G.nodes[node_id]
        node_lat, node_lon = node_data["y"], node_data["x"]  # osmnx stores lat=y, lon=x

        dist_km = haversine_distance(row["lat"], row["lon"], node_lat, node_lon)
        status = "OK"
        if dist_km > WARNING_THRESHOLD_KM:
            status = "CHECK THIS"
            issues.append((row["name"], dist_km))

        print(f"{row['name']:<25} {dist_km:<20.3f} {status}")

    print("-" * 60)
    if issues:
        print(f"\n{len(issues)} attraction(s) snapped further than {WARNING_THRESHOLD_KM} km:")
        for name, dist in issues:
            print(f"  - {name}: {dist:.2f} km away from nearest road node")
        print("Check these coordinates against Google Maps, and confirm they fall inside your bounding box.")
    else:
        print("\nAll attractions snapped cleanly. Week 1 data layer is solid.")


if __name__ == "__main__":
    validate()