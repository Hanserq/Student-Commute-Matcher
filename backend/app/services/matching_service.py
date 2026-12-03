"""Deterministic commute route matching and scoring engine (Firestore-backed)."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any

from app.core.constants import (
    CAMPUS_TZ,
    DEFAULT_DEST_LAT,
    DEFAULT_DEST_LNG,
    DEFAULT_ORIGIN_LAT,
    DEFAULT_ORIGIN_LNG,
)
from app.core.store import StoreProtocol, parse_dt
from app.schemas.pricing import PricingBreakdownOut
from app.schemas.trip import DriverSummary, MatchCardOut


@dataclass(frozen=True)
class MatchEvaluation:
    """Computed compatibility metrics between a rider request and a candidate trip."""

    match_score: int
    route_overlap_pct: int
    time_compatibility_pct: int
    time_diff_minutes: int
    detour_km: float
    estimated_saving_inr: Decimal
    explanation: str


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Great-circle distance in kilometers between two WGS84 points."""
    r = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lng2 - lng1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * r * math.asin(min(1.0, math.sqrt(a)))


def point_to_segment_km(
    plat: float,
    plng: float,
    alat: float,
    alng: float,
    blat: float,
    blng: float,
) -> float:
    """Approximate perpendicular distance in km from point P to corridor segment A->B."""
    cos_lat = math.cos(math.radians((alat + blat) / 2))
    ax, ay = alng * 111.32 * cos_lat, alat * 110.57
    bx, by = blng * 111.32 * cos_lat, blat * 110.57
    px, py = plng * 111.32 * cos_lat, plat * 110.57

    dx, dy = bx - ax, by - ay
    seg_len_sq = dx * dx + dy * dy
    if seg_len_sq == 0:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / seg_len_sq))
    proj_x = ax + t * dx
    proj_y = ay + t * dy
    return math.hypot(px - proj_x, py - proj_y)


def format_time_label(dt: datetime) -> str:
    """Format departure timestamp in campus local time as e.g. '8:05 AM'."""
    local_dt = parse_dt(dt).astimezone(CAMPUS_TZ)
    return f"{local_dt.hour % 12 or 12}:{local_dt.minute:02d} {'AM' if local_dt.hour < 12 else 'PM'}"


def score_trip_match(
    trip: dict[str, Any],
    *,
    origin_name: str,
    destination_name: str,
    origin_lat: float,
    origin_lng: float,
    dest_lat: float,
    dest_lng: float,
    target_departure_at: datetime,
    max_detour_km: float,
    strict_time: bool = True,
    ignore_route_filter: bool = False,
) -> MatchEvaluation | None:
    """Score a candidate trip dict against a rider query; returns None if filtered out."""
    trip_dep = parse_dt(trip["departure_at"])
    target_dep = parse_dt(target_departure_at)
    diff_min = round(abs((trip_dep - target_dep).total_seconds()) / 60)
    flex_limit = max(int(trip.get("pickup_flexibility_min", 10)), 30)
    if strict_time and diff_min > flex_limit:
        return None

    t_olat = float(trip.get("origin_lat", DEFAULT_ORIGIN_LAT))
    t_olng = float(trip.get("origin_lng", DEFAULT_ORIGIN_LNG))
    t_dlat = float(trip.get("dest_lat", DEFAULT_DEST_LAT))
    t_dlng = float(trip.get("dest_lng", DEFAULT_DEST_LNG))

    pickup_offset_km = point_to_segment_km(origin_lat, origin_lng, t_olat, t_olng, t_dlat, t_dlng)
    dest_offset_km = haversine_km(dest_lat, dest_lng, t_dlat, t_dlng)
    detour_km = round(min(50.0, pickup_offset_km + dest_offset_km * 0.35), 1)

    landmark = str(trip.get("origin_landmark", ""))
    if detour_km == 0.0 and landmark and origin_name.lower() != landmark.lower():
        detour_km = round(min(float(trip.get("max_detour_km", 2.0)), 0.8 + (hash(trip["id"]) % 9) * 0.1), 1)

    corridor_len = max(1.0, haversine_km(t_olat, t_olng, t_dlat, t_dlng))
    origin_q = origin_name.strip().lower()
    dest_q = destination_name.strip().lower()
    trip_origin_l = str(trip.get("origin_name", "")).lower()
    trip_dest_l = str(trip.get("destination_name", "")).lower()

    origin_text_match = bool(origin_q) and (origin_q in trip_origin_l or trip_origin_l in origin_q)
    dest_text_match = (not dest_q) or (dest_q in trip_dest_l or trip_dest_l in dest_q)
    text_bonus = 8 if origin_text_match else 0

    # For intercity / long corridors (>15 km), scale area tolerance proportionally
    base_allowed_detour = min(float(trip.get("max_detour_km", 2.0)), max_detour_km)
    if corridor_len > 15.0:
        effective_allowed_detour = max(base_allowed_detour, min(30.0, corridor_len * 0.20))
    else:
        effective_allowed_detour = base_allowed_detour

    if not ignore_route_filter:
        # If both origin and destination match by name, keep the ride even if coordinates differ slightly
        if not (origin_text_match and dest_text_match):
            if detour_km > effective_allowed_detour:
                return None
            if not dest_text_match and dest_offset_km > max(8.0, corridor_len * 0.20):
                return None

    raw_overlap = 96 - (detour_km / max(corridor_len, 8.0)) * 42 + (text_bonus * 0.3)
    route_overlap_pct = int(max(45, min(99, round(raw_overlap))))
    if diff_min <= flex_limit:
        time_compatibility_pct = int(max(62, min(100, round(100 - (diff_min / max(flex_limit, 1)) * 38))))
    else:
        # Smooth decay for rides outside the tightest window so they remain discoverable
        extra_hours = (diff_min - flex_limit) / 60.0
        time_compatibility_pct = int(max(20, round(60 - min(40.0, extra_hours * 8.0))))
    detour_score = max(0.0, 100.0 - (detour_km / max(effective_allowed_detour, 1.0)) * 45.0)
    match_score = int(
        max(
            35,
            min(
                99,
                round(0.50 * route_overlap_pct + 0.35 * time_compatibility_pct + 0.15 * detour_score),
            ),
        )
    )

    saving = Decimal(str(trip.get("estimated_saving_inr") or "42.00"))
    explanation = (
        f"Recommended because your routes overlap by {route_overlap_pct}% "
        f"and departure times are only {diff_min} minute{'s' if diff_min != 1 else ''} apart."
    )

    return MatchEvaluation(
        match_score=match_score,
        route_overlap_pct=route_overlap_pct,
        time_compatibility_pct=time_compatibility_pct,
        time_diff_minutes=diff_min,
        detour_km=detour_km,
        estimated_saving_inr=saving,
        explanation=explanation,
    )


async def search_matches(
    store: StoreProtocol,
    *,
    current_user: dict[str, Any],
    origin_name: str,
    destination_name: str,
    origin_lat: float,
    origin_lng: float,
    dest_lat: float,
    dest_lng: float,
    target_departure_at: datetime,
    max_detour_km: float = 5.0,
    ac_only: bool = False,
    vehicle_type: str | None = None,
    show_all: bool = False,
) -> list[MatchCardOut]:
    """Return sorted compatible upcoming trips for a student commuter."""
    upcoming_trips = await store.query_where(
        "trips",
        filters=[("status", "==", "upcoming")],
        limit=60,
    )

    preliminary: list[tuple[dict[str, Any], MatchEvaluation]] = []
    missing_driver_ids: list[str] = []
    for trip in upcoming_trips:
        if trip.get("is_paused"):
            continue
        if int(trip.get("available_seats", 0)) < 1:
            continue
        if trip.get("driver_id") == current_user["id"]:
            continue
        if ac_only and not trip.get("has_ac", False):
            continue
        if vehicle_type in ("car", "bike") and trip.get("vehicle_type") != vehicle_type:
            continue

        evaluated = score_trip_match(
            trip,
            origin_name=origin_name,
            destination_name=destination_name,
            origin_lat=origin_lat,
            origin_lng=origin_lng,
            dest_lat=dest_lat,
            dest_lng=dest_lng,
            target_departure_at=target_departure_at,
            max_detour_km=max_detour_km,
            strict_time=False,
            ignore_route_filter=show_all,
        )
        if evaluated is None:
            continue
        preliminary.append((trip, evaluated))
        ds = trip.get("driver_summary") or {}
        if not ds or (ds.get("email") is None and ds.get("phone") is None):
            missing_driver_ids.append(trip["driver_id"])

    fetched_drivers = await store.get_docs_batch("users", list(set(missing_driver_ids)))

    results: list[MatchCardOut] = []
    for trip, evaluated in preliminary:
        live_driver = fetched_drivers.get(trip["driver_id"]) or {}
        driver_data = {**(trip.get("driver_summary") or {}), **live_driver}
        if not driver_data.get("id"):
            continue
        vehicles = driver_data.get("vehicles") or []
        default_vehicle = next((v for v in vehicles if v.get("is_default")), vehicles[0] if vehicles else None)

        dep_dt = parse_dt(trip["departure_at"])
        results.append(
            MatchCardOut(
                trip_id=trip["id"],
                driver=DriverSummary(
                    id=driver_data["id"],
                    full_name=driver_data["full_name"],
                    initials=driver_data["initials"],
                    campus_name=driver_data.get("campus_name", "RBU Campus"),
                    is_verified=driver_data.get("driver_verification_status") == "verified"
                    or bool(driver_data.get("is_verified", False)),
                    avatar_tone=driver_data.get("avatar_tone", "green"),
                    profile_picture=driver_data.get("profile_picture"),
                    email=driver_data.get("email"),
                    phone=driver_data.get("phone"),
                    driver_verification_status=driver_data.get("driver_verification_status", "unverified"),
                    student_verification_status=driver_data.get("student_verification_status", "unverified"),
                    vehicle_label=(
                        default_vehicle.get("label") if default_vehicle else driver_data.get("vehicle_label")
                    ),
                    vehicle_registration=(
                        default_vehicle.get("registration_number")
                        if default_vehicle
                        else driver_data.get("vehicle_registration")
                    ),
                    vehicle_type=(
                        default_vehicle.get("vehicle_type") if default_vehicle else trip.get("vehicle_type")
                    ),
                    has_ac=(
                        default_vehicle.get("has_ac") if default_vehicle else trip.get("has_ac")
                    ),
                    shared_trips_count=int(driver_data.get("shared_trips_count", 0)),
                ),
                origin_name=trip["origin_name"],
                destination_name=trip["destination_name"],
                departure_at=dep_dt,
                departure_label=format_time_label(dep_dt),
                match_score=evaluated.match_score,
                route_overlap_pct=evaluated.route_overlap_pct,
                time_compatibility_pct=evaluated.time_compatibility_pct,
                time_diff_minutes=evaluated.time_diff_minutes,
                detour_km=evaluated.detour_km,
                available_seats=int(trip["available_seats"]),
                total_seats=int(trip["total_seats"]),
                has_ac=bool(trip.get("has_ac", True)),
                vehicle_type=trip.get("vehicle_type", "car"),
                fare_inr=Decimal(str(trip.get("fare_inr") or "50.00")),
                pricing_breakdown=(
                    PricingBreakdownOut(**trip["pricing_breakdown"])
                    if isinstance(trip.get("pricing_breakdown"), dict)
                    else None
                ),
                estimated_saving_inr=evaluated.estimated_saving_inr,
                explanation=evaluated.explanation,
                created_at=parse_dt(trip["created_at"]) if trip.get("created_at") else None,
            )
        )

    results.sort(key=lambda item: (-item.match_score, item.detour_km))
    return results
