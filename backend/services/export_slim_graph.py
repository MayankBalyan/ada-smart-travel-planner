"""
Exports the road graph to a small file the web app can load without osmnx.

delhi_roads.graphml (43 MB) keeps every OpenStreetMap attribute: street
names, road types, curve geometry and so on. The planner only needs each
junction's position and each road segment's length, so we save just those
as numpy arrays. Loading this file takes about 180 MB of RAM instead of
about 800 MB, which lets the app run on a free 512 MB host.

Run once after load_graph.py (and again only if the graph changes):
    python export_slim_graph.py
"""

import os
import numpy as np
import osmnx as ox

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "data")
GRAPHML_PATH = os.path.join(DATA_DIR, "delhi_roads.graphml")
SLIM_GRAPH_PATH = os.path.join(DATA_DIR, "road_graph.npz")


def export_slim_graph():
    print("Loading full road graph...")
    G = ox.load_graphml(GRAPHML_PATH)

    nodes = list(G.nodes)
    edges = list(G.edges(data="length"))  # (u, v, length) for every directed edge

    np.savez_compressed(
        SLIM_GRAPH_PATH,
        node_id=np.array(nodes, dtype=np.int64),
        lat=np.array([G.nodes[n]["y"] for n in nodes]),
        lon=np.array([G.nodes[n]["x"] for n in nodes]),
        edge_u=np.array([u for u, _, _ in edges], dtype=np.int64),
        edge_v=np.array([v for _, v, _ in edges], dtype=np.int64),
        edge_length=np.array([length for _, _, length in edges]),
    )
    size_mb = os.path.getsize(SLIM_GRAPH_PATH) / 2**20
    print(f"Saved {len(nodes)} nodes and {len(edges)} edges to {SLIM_GRAPH_PATH} ({size_mb:.1f} MB)")


if __name__ == "__main__":
    export_slim_graph()
