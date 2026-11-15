# Smart Delhi Travel Planner

ADA project, 3rd semester (2026). Plans the best one-day trip across Delhi
attractions within your time and money budget, using real road distances.

## Algorithms

| Step | Algorithm | File |
|---|---|---|
| Snap attractions to roads | Haversine distance | `backend/services/haversine.py` |
| Distances between attractions | Dijkstra | `backend/services/build_distance_matrix.py` |
| Best set and order of stops | Bitmask DP | `backend/services/bitmask_dp.py` |
| Road route for each leg | A* | `backend/services/astar_route.py` |

`backend/services/plan_trip.py` connects these into one pipeline, and
`backend/app.py` serves it with Flask.

## Run locally

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python backend/app.py
```

Open http://localhost:5000.

## Tests

```bash
cd backend/services
python test_bitmask_dp.py     # compares the DP against brute force
python test_api_matrix.py     # needs app.py running
```

## Rebuilding the data (optional)

The files in `backend/data/` are already generated. To rebuild them, run these
from `backend/services/` in this order: `load_graph.py` (needs internet),
`snap_attractions.py`, `validate_snapping.py`, `build_distance_matrix.py`.
