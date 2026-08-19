"""
Fetches the Delhi road network DIRECTLY via osmnx (which calls the Overpass
API internally) and saves it as .graphml for fast reloading later.

This skips the manual Overpass Turbo download entirely -- no need to export
JSON/GeoJSON/XML by hand and worry about format mismatches. osmnx handles
the Overpass query and parsing for you, and hands back a ready-to-use graph.

Requires an internet connection when you run it (fetches from Overpass API).

Usage:
    python load_graph.py
"""

import os
import osmnx as ox

# Bounding box covering central/south Delhi -- adjust if your attractions
# fall outside this box (north, south, east, west)
NORTH, SOUTH, EAST, WEST = 28.68, 28.50, 77.28, 77.10

GRAPHML_OUT_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "delhi_roads.graphml")


def fetch_and_save_graph():
    print("Fetching road network from Overpass API via osmnx... (10-60s depending on connection)")

    # bbox argument order in recent osmnx versions is (left, bottom, right, top)
    # i.e. (west, south, east, north) -- if this errors, check your osmnx version's
    # expected argument order with help(ox.graph_from_bbox)
    G = ox.graph_from_bbox(
        bbox=(WEST, SOUTH, EAST, NORTH),
        network_type="drive",
        simplify=True,
    )

    print(f"Loaded graph: {len(G.nodes)} nodes, {len(G.edges)} edges")

    if len(G.nodes) < 100:
        print("WARNING: very few nodes loaded. Check your bounding box coordinates.")

    ox.save_graphml(G, filepath=GRAPHML_OUT_PATH)
    print(f"Saved graph to {GRAPHML_OUT_PATH}")

    return G


if __name__ == "__main__":
    fetch_and_save_graph()