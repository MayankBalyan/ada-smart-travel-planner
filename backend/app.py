"""
Flask API for Smart Delhi Travel Planner.

Exposes the full pipeline (interest filtering -> Dijkstra distances ->
Bitmask DP -> A* routing) as HTTP endpoints the frontend can call.

Run with:
    python app.py
Then test with:
    curl -X POST http://localhost:5000/plan -H "Content-Type: application/json" \
      -d '{"start_lat":28.5535,"start_lon":77.2588,"time_budget_hours":8,"cost_budget":5000,"interests":["historical","nature"]}'
"""

import sys
import os
import math
from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS

# Make sure we can import from services/
sys.path.append(os.path.join(os.path.dirname(__file__), "services"))

from plan_trip import (  # noqa: E402
    TripPlanner, MAX_DP_CANDIDATES, AVG_SPEED_KMH,
    AUTO_BASE_FARE, AUTO_BASE_KM, AUTO_PER_KM, WALK_MAX_KM,
)

# frontend/ sits one level up from backend/, next to it
FRONTEND_DIR = os.path.join(os.path.dirname(__file__), "..", "frontend")

MAX_TIME_BUDGET_HOURS = 24

app = Flask(__name__)
CORS(app)  # allows the frontend (served from a different port) to call this API

# Load the road graph and matrices once at startup, not per request
planner = TripPlanner()


@app.route("/", methods=["GET"])
def home():
    """Serves the frontend's index.html as the home page."""
    return send_from_directory(FRONTEND_DIR, "index.html")


@app.route("/health", methods=["GET"])
def health():
    """Simple check to confirm the server is running."""
    return jsonify({"status": "ok"})


@app.route("/attractions", methods=["GET"])
def attractions():
    """Everything the frontend needs to draw the map and build the form."""
    return jsonify({
        "attractions": planner.list_attractions(),
        "categories": planner.categories,
        "bounds": planner.bounds,
        "max_dp_candidates": MAX_DP_CANDIDATES,
        "avg_speed_kmh": AVG_SPEED_KMH,
        "auto_fare": {
            "base_fare": AUTO_BASE_FARE,
            "base_km": AUTO_BASE_KM,
            "per_km": AUTO_PER_KM,
            "walk_max_km": WALK_MAX_KM,
        },
    })


def _parse_number(data, field):
    value = data[field]
    # bool is a subclass of int in Python -- reject it explicitly
    if isinstance(value, bool):
        raise ValueError(f"{field} must be a number")
    value = float(value)
    if not math.isfinite(value):
        raise ValueError(f"{field} must be a finite number")
    return value


@app.route("/plan", methods=["POST"])
def plan():
    """
    Expects JSON body:
    {
        "start_lat": 28.5535,
        "start_lon": 77.2588,
        "time_budget_hours": 8,
        "cost_budget": 5000,
        "interests": ["historical", "nature"],
        "return_to_start": false,         # optional
        "auto_fares": true                # optional: count auto-rickshaw fares
    }

    Returns JSON:
    {
        "itinerary": [ {id, name, category, lat, lon, duration_min, fee,
                        score, arrive_min, depart_min}, ... ],
        "total_score", "total_time_min", "total_distance_km",
        "total_cost",                      # entry fees + auto fares
        "total_entry_fees", "total_fare",
        "legs": [ {from, to, distance_km, drive_min, fare, coords}, ... ],
        "stats": {candidates_matching, candidates_feasible, candidates_used,
                  states_explored, state_space, dp_ms, total_ms}
    }
    """
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Request body must be a JSON object"}), 400

    # --- Basic input validation ---
    required_fields = ["start_lat", "start_lon", "time_budget_hours", "cost_budget", "interests"]
    missing = [f for f in required_fields if f not in data]
    if missing:
        return jsonify({"error": f"Missing required fields: {missing}"}), 400

    try:
        start_lat = _parse_number(data, "start_lat")
        start_lon = _parse_number(data, "start_lon")
        time_budget_hours = _parse_number(data, "time_budget_hours")
        cost_budget = _parse_number(data, "cost_budget")
    except (ValueError, TypeError) as e:
        return jsonify({"error": f"Invalid input: {e}"}), 400

    if not 0 < time_budget_hours <= MAX_TIME_BUDGET_HOURS:
        return jsonify({"error": f"time_budget_hours must be between 0 and {MAX_TIME_BUDGET_HOURS}"}), 400
    if cost_budget < 0:
        return jsonify({"error": "cost_budget cannot be negative"}), 400

    interests = data["interests"]
    if not isinstance(interests, list) or len(interests) == 0:
        return jsonify({"error": "interests must be a non-empty list"}), 400
    unknown = [i for i in interests if i not in planner.categories]
    if unknown:
        return jsonify({"error": f"Unknown interests: {unknown}. "
                                 f"Valid options: {planner.categories}"}), 400

    return_to_start = data.get("return_to_start", False)
    if not isinstance(return_to_start, bool):
        return jsonify({"error": "return_to_start must be true or false"}), 400

    auto_fares = data.get("auto_fares", True)
    if not isinstance(auto_fares, bool):
        return jsonify({"error": "auto_fares must be true or false"}), 400

    # The road graph only covers central/south Delhi -- a start point outside
    # it would silently snap to a far-away edge node and give wrong times
    if not planner.in_bounds(start_lat, start_lon):
        return jsonify({"error": "Starting point is outside the area covered by the road map "
                                 "(central/south Delhi). Please pick a point inside the "
                                 "highlighted area."}), 400

    # --- Run the pipeline ---
    try:
        result = planner.plan(
            start_lat=start_lat,
            start_lon=start_lon,
            time_budget_hours=time_budget_hours,
            cost_budget=cost_budget,
            interests=interests,
            return_to_start=return_to_start,
            auto_fares=auto_fares,
        )
    except Exception as e:
        # In production you'd log this properly; for a student project,
        # returning the error message helps you debug from the frontend too
        return jsonify({"error": f"Planning failed: {str(e)}"}), 500

    return jsonify(result), 200


if __name__ == "__main__":
    app.run(debug=True, port=5000)
