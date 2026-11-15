"""
Test matrix: hits the /plan endpoint with several different input
combinations to sanity-check outputs before your evaluation.

Covers: normal cases, edge cases (very tight budget/time), single-interest
queries, and different starting locations.

Make sure your Flask server (app.py) is running before running this script.

Usage:
    python test_api_matrix.py
"""

import requests
import time

API_URL = "http://localhost:5000/plan"

TEST_CASES = [
    {
        "label": "Synopsis example (Lotus Temple, 8h, Rs5000, historical+nature)",
        "payload": {
            "start_lat": 28.5535, "start_lon": 77.2588,
            "time_budget_hours": 8, "cost_budget": 5000,
            "interests": ["historical", "nature"]
        }
    },
    {
        "label": "Short trip (India Gate, 3h, Rs1000, historical only)",
        "payload": {
            "start_lat": 28.6129, "start_lon": 77.2295,
            "time_budget_hours": 3, "cost_budget": 1000,
            "interests": ["historical"]
        }
    },
    {
        "label": "Full day, generous budget (Connaught Place, 10h, Rs10000, all interests)",
        "payload": {
            "start_lat": 28.6315, "start_lon": 77.2167,
            "time_budget_hours": 10, "cost_budget": 10000,
            "interests": ["historical", "nature", "shopping", "entertainment"]
        }
    },
    {
        "label": "Shopping-only trip (Khan Market, 5h, Rs2000, shopping)",
        "payload": {
            "start_lat": 28.6001, "start_lon": 77.2267,
            "time_budget_hours": 5, "cost_budget": 2000,
            "interests": ["shopping"]
        }
    },
    {
        "label": "EDGE CASE: extremely tight time (30 min, Rs5000, historical)",
        "payload": {
            "start_lat": 28.5535, "start_lon": 77.2588,
            "time_budget_hours": 0.5, "cost_budget": 5000,
            "interests": ["historical"]
        }
    },
    {
        "label": "EDGE CASE: zero budget (8h, Rs0, historical)",
        "payload": {
            "start_lat": 28.5535, "start_lon": 77.2588,
            "time_budget_hours": 8, "cost_budget": 0,
            "interests": ["historical"]
        }
    },
    {
        "label": "EDGE CASE: very generous everything (16h, Rs50000, all interests)",
        "payload": {
            "start_lat": 28.5535, "start_lon": 77.2588,
            "time_budget_hours": 16, "cost_budget": 50000,
            "interests": ["historical", "nature", "shopping", "entertainment"]
        }
    },
    {
        "label": "EDGE CASE: missing required field (no interests key)",
        "payload": {
            "start_lat": 28.5535, "start_lon": 77.2588,
            "time_budget_hours": 8, "cost_budget": 5000
        }
    },
]


def run_tests():
    print(f"Running {len(TEST_CASES)} test cases against {API_URL}\n")
    print("=" * 80)

    results_summary = []

    for i, case in enumerate(TEST_CASES, start=1):
        print(f"\n[Test {i}] {case['label']}")
        print("-" * 80)

        start = time.time()
        try:
            response = requests.post(API_URL, json=case["payload"], timeout=30)
            elapsed = time.time() - start

            print(f"Status: {response.status_code} | Response time: {elapsed:.2f}s")

            data = response.json()

            if response.status_code != 200:
                print(f"Error response: {data}")
                results_summary.append((case["label"], "ERROR", elapsed))
                continue

            if "itinerary" not in data or len(data["itinerary"]) == 0:
                msg = data.get("message", "No itinerary returned")
                print(f"No itinerary: {msg}")
                results_summary.append((case["label"], "NO ITINERARY", elapsed))
                continue

            print(f"Itinerary ({len(data['itinerary'])} stops):")
            for stop in data["itinerary"]:
                print(f"  - {stop['name']} ({stop['category']}, {stop['duration_min']}min, Rs{stop['fee']})")
            print(f"Total: score={data['total_score']}, time={data['total_time_min']}min, cost=Rs{data['total_cost']}")

            # Sanity checks
            issues = []
            if data["total_time_min"] > case["payload"]["time_budget_hours"] * 60 + 0.01:
                issues.append("TIME BUDGET EXCEEDED")
            if data["total_cost"] > case["payload"]["cost_budget"] + 0.01:
                issues.append("COST BUDGET EXCEEDED")
            # One leg per stop, plus the ride back for a round trip
            expected_legs = len(data["itinerary"]) + (1 if data.get("return_to_start") else 0)
            if len(data.get("legs", [])) != expected_legs:
                issues.append(f"LEG COUNT MISMATCH ({len(data.get('legs', []))} legs, expected {expected_legs})")

            if issues:
                print(f"ISSUES FOUND: {', '.join(issues)}")
                results_summary.append((case["label"], f"ISSUES: {issues}", elapsed))
            else:
                results_summary.append((case["label"], "PASS", elapsed))

        except requests.exceptions.ConnectionError:
            print("CONNECTION FAILED - is app.py running on localhost:5000?")
            results_summary.append((case["label"], "CONNECTION FAILED", None))
            break
        except Exception as e:
            print(f"UNEXPECTED ERROR: {e}")
            results_summary.append((case["label"], f"EXCEPTION: {e}", None))

    # --- Summary table ---
    print("\n" + "=" * 80)
    print("SUMMARY")
    print("=" * 80)
    for label, status, elapsed in results_summary:
        time_str = f"{elapsed:.2f}s" if elapsed is not None else "N/A"
        print(f"{status:<20} {time_str:<8} {label}")


if __name__ == "__main__":
    run_tests()