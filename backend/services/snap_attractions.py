"""
Snaps every attraction in attractions.csv to its nearest node in the road
network graph. This mapping (attraction_id -> road_node_id) is what lets
Dijkstra/A* route between attractions using the actual road network.

Usage:
    python snap_attractions.py
"""

import os
import pandas as pd
import osmnx as ox

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "data")
GRAPHML_PATH = os.path.join(DATA_DIR, "delhi_roads.graphml")
ATTRACTIONS_CSV = os.path.join(DATA_DIR, "attractions.csv")
OUTPUT_CSV = os.path.join(DATA_DIR, "attractions_snapped.csv")


def snap_attractions():
    print("Loading road graph...")
    G = ox.load_graphml(GRAPHML_PATH)

    print("Loading attractions...")
    df = pd.read_csv(ATTRACTIONS_CSV)

    # osmnx expects X=longitude, Y=latitude (note the order!)
    nearest_nodes = ox.distance.nearest_nodes(
        G, X=df["lon"].values, Y=df["lat"].values
    )
    df["nearest_node_id"] = nearest_nodes

    df.to_csv(OUTPUT_CSV, index=False)
    print(f"Saved snapped attractions to {OUTPUT_CSV}")
    print(df[["id", "name", "nearest_node_id"]].to_string(index=False))

    return df


if __name__ == "__main__":
    snap_attractions()