"""
Flask API for Smart Delhi Travel Planner.

Exposes the full pipeline (interest filtering -> Dijkstra distances ->
Bitmask DP -> A* routing) as a single HTTP endpoint the frontend can call.

Run with:
    python app.py
Then test with:
    curl -X POST http://localhost:5000/plan -H "Content-Type: application/json" \
      -d '{"start_lat":28.5535,"start_lon":77.2588,"time_budget_hours":8,"cost_budget":5000,"interests":["historical","nature"]}'
"""

import sys
import os
from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS

# Make sure we can import from services/
sys.path.append(os.path.join(os.path.dirname(__file__), "services"))

from plan_trip import plan_trip  # noqa: E402

# frontend/ sits one level up from backend/, next to it
FRONTEND_DIR = os.path.join(os.path.dirname(__file__), "..", "frontend")

app = Flask(__name__)
CORS(app)  # allows the frontend (served from a different port) to call this API


@app.route("/", methods=["GET"])
def home():
    """Serves the frontend's index.html as the home page."""
    return send_from_directory(FRONTEND_DIR, "index.html")


@app.route("/health", methods=["GET"])
def health():
    """Simple check to confirm the server is running."""
    return jsonify({"status": "ok"})


@app.route("/plan", methods=["POST"])
def plan():
    """
    Expects JSON body:
    {
        "start_lat": 28.5535,
        "start_lon": 77.2588,
        "time_budget_hours": 8,
        "cost_budget": 5000,
        "interests": ["historical", "nature"]
    }

    Returns JSON:
    {
        "itinerary": [ {name, duration, fee, score}, ... ],
        "total_score": ...,
        "total_time_min": ...,
        "total_cost": ...,
        "routes": [ [[lat,lon], [lat,lon], ...], ... ]  # one list per leg
    }
    """
    data = request.get_json(force=True)

    # --- Basic input validation ---
    required_fields = ["start_lat", "start_lon", "time_budget_hours", "cost_budget", "interests"]
    missing = [f for f in required_fields if f not in data]
    if missing:
        return jsonify({"error": f"Missing required fields: {missing}"}), 400

    try:
        start_lat = float(data["start_lat"])
        start_lon = float(data["start_lon"])
        time_budget_hours = float(data["time_budget_hours"])
        cost_budget = float(data["cost_budget"])
        interests = data["interests"]

        if not isinstance(interests, list) or len(interests) == 0:
            return jsonify({"error": "interests must be a non-empty list"}), 400

    except (ValueError, TypeError) as e:
        return jsonify({"error": f"Invalid input types: {e}"}), 400

    # --- Run the pipeline ---
    try:
        path, (score, total_time, total_cost), routes = plan_trip(
            start_lat=start_lat,
            start_lon=start_lon,
            time_budget_hours=time_budget_hours,
            cost_budget=cost_budget,
            interests=interests,
        )
    except Exception as e:
        # In production you'd log this properly; for a student project,
        # returning the error message helps you debug from the frontend too
        return jsonify({"error": f"Planning failed: {str(e)}"}), 500

    if not path:
        return jsonify({
            "itinerary": [],
            "message": "No feasible itinerary found within the given time/budget."
        }), 200

    # Re-load attraction details for the response (plan_trip already did this
    # internally, but doesn't return the full dicts -- quick reload here)
    import pandas as pd
    attractions_df = pd.read_csv(
        os.path.join(os.path.dirname(__file__), "data", "attractions_snapped.csv")
    )
    candidates = attractions_df[attractions_df["category"].isin(interests)].reset_index(drop=True)

    itinerary_response = []
    for idx in path:
        row = candidates.iloc[idx]
        itinerary_response.append({
            "name": row["name"],
            "category": row["category"],
            "duration_min": int(row["avg_visit_duration_min"]),
            "fee": float(row["entry_fee"]),
            "score": float(row["satisfaction_score"]),
        })

    response = {
        "itinerary": itinerary_response,
        "total_score": round(float(score), 2),
        "total_time_min": round(float(total_time), 1),
        "total_cost": round(float(total_cost), 2),
        "routes": routes,  # list of [[lat, lon], ...] polylines, one per leg
    }

    return jsonify(response), 200


if __name__ == "__main__":
    app.run(debug=True, port=5000)


