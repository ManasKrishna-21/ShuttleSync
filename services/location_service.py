"""
services/location_service.py — GPS processing: nearest stop detection, arrival events.
"""

import math
from models.route import get_stops_for_route
from config import STOP_ARRIVAL_RADIUS_METRES


def haversine(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Return great-circle distance in metres between two GPS points."""
    R = 6_371_000  # Earth radius in metres
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlam = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2)**2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlam / 2)**2
    return 2 * R * math.asin(math.sqrt(a))


def nearest_stop(lat: float, lon: float, stops: list) -> dict:
    """
    Given a list of stop dicts with lat/lon/stop_order, return the nearest stop
    plus its distance in metres.
    """
    best = None
    best_dist = float("inf")
    for stop in stops:
        d = haversine(lat, lon, stop["latitude"], stop["longitude"])
        if d < best_dist:
            best_dist = d
            best = stop
    return {"stop": best, "distance_m": best_dist}


def is_at_stop(distance_m: float) -> bool:
    return distance_m <= STOP_ARRIVAL_RADIUS_METRES


def process_location_update(bus_id: int, lat: float, lon: float, route_id: int) -> dict:
    """
    Full processing pipeline for a new GPS coord from driver:
    - Finds nearest stop
    - Flags if bus is at stop
    - Returns enriched location info dict
    """
    stops = get_stops_for_route(route_id)
    result = nearest_stop(lat, lon, stops)
    near_stop = result["stop"]
    dist = result["distance_m"]

    # Count stops ahead (stops with order > current nearest, excluding college which is last)
    stops_ahead = [s for s in stops if near_stop and s["stop_order"] > near_stop["stop_order"]]

    return {
        "bus_id":       bus_id,
        "latitude":     lat,
        "longitude":    lon,
        "nearest_stop": near_stop,
        "distance_to_nearest_m": round(dist, 1),
        "at_stop":      is_at_stop(dist),
        "stops_ahead":  len(stops_ahead),
    }


def stops_between(current_stop_order: int, target_stop_order: int, stops: list) -> list:
    """Return stops between current (exclusive) and target (inclusive)."""
    return [s for s in stops
            if current_stop_order < s["stop_order"] <= target_stop_order]


def distance_to_stop(lat: float, lon: float, stop: dict) -> float:
    return haversine(lat, lon, stop["latitude"], stop["longitude"])
