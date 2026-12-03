"""Trip creation, transactional seat reservation, incoming requests, and timeline queries."""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any

from fastapi import HTTPException, status

from app.core.cache import public_stats_cache
from app.core.constants import DEFAULT_DEST_LAT, DEFAULT_DEST_LNG
from app.core.store import StoreProtocol, parse_dt, utc_now_iso
from app.schemas.pricing import PricingBreakdownOut, PricingQuoteRequest
from app.schemas.trip import (
    DriverSummary,
    IncomingRequestsResponse,
    IncomingRideRequestItem,
    PassengerChip,
    RideRequestCreate,
    TripCreate,
    TripProgressUpdate,
    TripsListResponse,
    TripTimelineItem,
)
from app.services.matching_service import score_trip_match
from app.services.pricing_service import get_pricing_quote
from app.services.wallet_service import (
    MIN_DRIVER_SECURITY_INR,
    apply_driver_cancellation_fee,
    apply_passenger_cancellation_fee,
    is_driver_security_met,
)


def build_driver_summary_dict(driver: dict[str, Any]) -> dict[str, Any]:
    """Build serializable driver summary dict for embedding on trip documents."""
    vehicles = driver.get("vehicles") or []
    default_vehicle = next((v for v in vehicles if v.get("is_default")), vehicles[0] if vehicles else None)
    return {
        "id": driver["id"],
        "full_name": driver["full_name"],
        "initials": driver["initials"],
        "campus_name": driver.get("campus_name", "RBU Campus"),
        "is_verified": driver.get("driver_verification_status") == "verified"
        or bool(driver.get("is_verified", True)),
        "avatar_tone": driver.get("avatar_tone", "green"),
        "profile_picture": driver.get("profile_picture"),
        "email": driver.get("email"),
        "phone": driver.get("phone"),
        "driver_verification_status": driver.get("driver_verification_status", "unverified"),
        "student_verification_status": driver.get("student_verification_status", "unverified"),
        "vehicle_label": (
            default_vehicle.get("label") if default_vehicle else driver.get("vehicle_label")
        ),
        "vehicle_registration": (
            default_vehicle.get("registration_number")
            if default_vehicle
            else driver.get("vehicle_registration")
        ),
        "vehicle_type": (
            default_vehicle.get("vehicle_type") if default_vehicle else driver.get("vehicle_type")
        ),
        "has_ac": (
            default_vehicle.get("has_ac") if default_vehicle else driver.get("has_ac")
        ),
        "shared_trips_count": int(driver.get("shared_trips_count", 0)),
    }


def build_passenger_summary_dict(passenger: dict[str, Any]) -> dict[str, Any]:
    """Build serializable passenger summary dict for embedding on ride_request documents."""
    return {
        "id": passenger["id"],
        "full_name": passenger["full_name"],
        "initials": passenger["initials"],
        "avatar_tone": passenger.get("avatar_tone", "green"),
        "profile_picture": passenger.get("profile_picture"),
        "email": passenger.get("email"),
        "phone": passenger.get("phone"),
        "campus_name": passenger.get("campus_name", "RBU Campus"),
        "shared_trips_count": int(passenger.get("shared_trips_count", 0)),
    }


def build_driver_summary(driver: dict[str, Any]) -> DriverSummary:
    """Build DriverSummary DTO from a user or embedded summary document."""
    return DriverSummary(**build_driver_summary_dict(driver))


def campus_stats_doc_id(campus_name: str) -> str:
    """Return normalized Firestore document ID for a campus's community stats."""
    return "".join(c if c.isalnum() else "_" for c in campus_name.strip().lower()).strip("_") or "default"


async def create_trip(
    store: StoreProtocol,
    driver: dict[str, Any],
    payload: TripCreate,
) -> dict[str, Any]:
    """Publish a new commute trip offered by a verified, active student driver."""
    if driver.get("is_banned"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your driver account has been permanently banned by an administrator.",
        )
    if driver.get("is_suspended"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your driver account is currently suspended pending admin review.",
        )
    if driver.get("profession", "student") == "student" and driver.get("student_verification_status", "unverified") != "verified":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Students must verify their Student ID card before offering rides.",
        )
    if driver.get("driver_verification_status", "unverified") != "verified":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only verified drivers can offer rides. Submit your driving licence and vehicle documents for verification.",
        )

    fresh_driver = await store.get_doc("users", driver["id"]) or driver
    if not is_driver_security_met(fresh_driver):
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail=(
                f"Drivers must maintain at least Rs {MIN_DRIVER_SECURITY_INR} in their Virtual "
                "Security Wallet before offering rides."
            ),
        )

    quote = await get_pricing_quote(
        PricingQuoteRequest(
            origin_lat=payload.origin_lat,
            origin_lng=payload.origin_lng,
            dest_lat=payload.dest_lat,
            dest_lng=payload.dest_lng,
            vehicle_type="bike" if payload.vehicle_type == "bike" else "car",
            has_ac=payload.has_ac if payload.vehicle_type == "car" else False,
            terrain_override=payload.terrain_override,
            weather_override=payload.weather_override,
        )
    )
    chosen_fare = payload.fare_inr if payload.fare_inr is not None else quote.recommended_fare_inr
    if chosen_fare < quote.min_allowed_fare_inr or chosen_fare > quote.max_allowed_fare_inr:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=(
                f"Fare must be between Rs {quote.min_allowed_fare_inr} and Rs {quote.max_allowed_fare_inr} "
                f"(within +/-20% of recommended Rs {quote.recommended_fare_inr})."
            ),
        )

    distance_km = quote.distance_km
    saving_per_seat = Decimal(str(round(distance_km * 2.55, 2)))
    co2_kg = round(distance_km * 0.145, 2)
    seats = 1 if payload.vehicle_type == "bike" else payload.total_seats

    trip_id = str(uuid.uuid4())
    trip_doc: dict[str, Any] = {
        "id": trip_id,
        "driver_id": driver["id"],
        "driver_summary": build_driver_summary_dict(fresh_driver),
        "origin_name": payload.origin_name,
        "origin_landmark": payload.origin_landmark,
        "origin_lat": payload.origin_lat,
        "origin_lng": payload.origin_lng,
        "destination_name": payload.destination_name,
        "destination_gate": payload.destination_gate,
        "dest_lat": payload.dest_lat,
        "dest_lng": payload.dest_lng,
        "route_waypoints": [
            {"name": payload.origin_name, "lat": payload.origin_lat, "lng": payload.origin_lng},
            {"name": payload.destination_name, "lat": payload.dest_lat, "lng": payload.dest_lng},
        ],
        "departure_at": parse_dt(payload.departure_at).isoformat(),
        "total_seats": seats,
        "available_seats": seats,
        "max_detour_km": payload.max_detour_km,
        "pickup_flexibility_min": payload.pickup_flexibility_min,
        "has_ac": payload.has_ac if payload.vehicle_type == "car" else False,
        "vehicle_type": payload.vehicle_type,
        "is_paused": False,
        "fare_inr": str(chosen_fare),
        "recommended_fare_inr": str(quote.recommended_fare_inr),
        "terrain_type": quote.terrain_type,
        "weather_condition": quote.weather_condition,
        "pricing_breakdown": quote.model_dump(mode="json"),
        "distance_traveled_km": 0.0,
        "estimated_distance_km": distance_km,
        "estimated_saving_inr": str(saving_per_seat),
        "estimated_co2_kg": co2_kg,
        "status": "upcoming",
        "created_at": utc_now_iso(),
    }
    return await store.set_doc("trips", trip_id, trip_doc)


async def update_trip_progress(
    store: StoreProtocol,
    driver: dict[str, Any],
    trip_id: str,
    payload: TripProgressUpdate,
) -> dict[str, Any]:
    """Update live distance traveled by driver on an upcoming/active trip."""
    trip = await store.get_doc("trips", trip_id)
    if trip is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trip not found")
    if trip.get("driver_id") != driver["id"]:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not the trip driver")
    if trip.get("status") not in ("upcoming", "active"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only upcoming or active trips can update distance progress",
        )
    updates: dict[str, Any] = {"distance_traveled_km": round(payload.distance_traveled_km, 2)}
    if payload.distance_traveled_km > 0 and trip.get("status") == "upcoming":
        updates["status"] = "active"
    return await store.update_doc("trips", trip_id, updates)


async def start_trip(
    store: StoreProtocol,
    driver: dict[str, Any],
    trip_id: str,
) -> dict[str, Any]:
    """Transition an offered trip from upcoming to active."""
    trip = await store.get_doc("trips", trip_id)
    if trip is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trip not found")
    if trip.get("driver_id") != driver["id"]:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not the trip driver")
    if trip.get("status") != "upcoming":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only upcoming trips can be started",
        )
    return await store.update_doc("trips", trip_id, {"status": "active"})


async def toggle_trip_pause(
    store: StoreProtocol,
    driver: dict[str, Any],
    trip_id: str,
) -> dict[str, Any]:
    """Toggle booking pause state on an offered trip."""
    trip = await store.get_doc("trips", trip_id)
    if trip is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trip not found")
    if trip.get("driver_id") != driver["id"]:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not the trip driver")
    if trip.get("status") not in ("upcoming", "active"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only active or upcoming trips can be paused",
        )
    return await store.update_doc("trips", trip_id, {"is_paused": not bool(trip.get("is_paused"))})


async def request_ride(
    store: StoreProtocol,
    passenger: dict[str, Any],
    payload: RideRequestCreate,
) -> dict[str, Any]:
    """Create a ride request on an available upcoming trip transactionally."""
    trip = await store.get_doc("trips", payload.trip_id)
    if trip is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trip not found")

    eval_result = score_trip_match(
        trip,
        origin_name=payload.pickup_name,
        destination_name=payload.dropoff_name,
        origin_lat=payload.pickup_lat,
        origin_lng=payload.pickup_lng,
        dest_lat=float(trip.get("dest_lat", DEFAULT_DEST_LAT)),
        dest_lng=float(trip.get("dest_lng", DEFAULT_DEST_LNG)),
        target_departure_at=parse_dt(trip["departure_at"]),
        max_detour_km=max(float(trip.get("max_detour_km", 2.0)), 5.0),
    )

    trip_fare = Decimal(str(trip.get("fare_inr", "50.00")))
    total_fare = trip_fare * payload.seats_requested
    req_id = str(uuid.uuid4())
    req_doc = {
        "id": req_id,
        "trip_id": payload.trip_id,
        "passenger_id": passenger["id"],
        "passenger_summary": build_passenger_summary_dict(passenger),
        "pickup_name": payload.pickup_name,
        "pickup_lat": payload.pickup_lat,
        "pickup_lng": payload.pickup_lng,
        "dropoff_name": payload.dropoff_name,
        "seats_requested": payload.seats_requested,
        "fare_inr": str(trip_fare),
        "total_fare_inr": str(total_fare),
        "match_score": eval_result.match_score if eval_result else 88,
        "route_overlap_pct": eval_result.route_overlap_pct if eval_result else 90,
        "time_compatibility_pct": eval_result.time_compatibility_pct if eval_result else 90,
        "detour_km": eval_result.detour_km if eval_result else 1.0,
        "estimated_saving_inr": str(trip.get("estimated_saving_inr", "42.00")),
        "status": "requested",
        "reassigned_from_trip_id": None,
        "created_at": utc_now_iso(),
    }
    return await store.create_ride_request_tx(
        trip_id=payload.trip_id,
        passenger_id=passenger["id"],
        request_doc=req_doc,
    )


async def accept_ride_request(
    store: StoreProtocol,
    driver: dict[str, Any],
    request_id: str,
) -> dict[str, Any]:
    """Accept a passenger request and atomically decrement available seats."""
    return await store.accept_ride_request_tx(request_id=request_id, driver_id=driver["id"])


async def decline_ride_request(
    store: StoreProtocol,
    driver: dict[str, Any],
    request_id: str,
) -> dict[str, Any]:
    """Decline a pending passenger request or remove an accepted passenger (charges convenience fee if late or >=2.5 km)."""
    req_before = await store.get_doc("ride_requests", request_id)
    updated = await store.decline_ride_request_tx(request_id=request_id, driver_id=driver["id"])
    if req_before and req_before.get("status") == "confirmed":
        trip = await store.get_doc("trips", req_before["trip_id"])
        if trip is not None:
            await apply_driver_cancellation_fee(
                store,
                driver_id=driver["id"],
                trip=trip,
                affected_requests=[req_before],
            )
    return updated


async def reopen_ride_request(
    store: StoreProtocol,
    driver: dict[str, Any],
    request_id: str,
) -> dict[str, Any]:
    """Move a declined or accepted request back to pending."""
    return await store.reopen_ride_request_tx(request_id=request_id, driver_id=driver["id"])


async def cancel_ride_request(
    store: StoreProtocol,
    passenger: dict[str, Any],
    request_id: str,
) -> dict[str, Any]:
    """Withdraw a passenger's ride request, restore seats, and apply convenience fee if late or >=2.5 km."""
    req_before = await store.get_doc("ride_requests", request_id)
    updated = await store.cancel_ride_request_tx(
        request_id=request_id, passenger_id=passenger["id"]
    )
    if req_before and req_before.get("status") == "confirmed":
        trip = await store.get_doc("trips", req_before["trip_id"])
        if trip is not None:
            await apply_passenger_cancellation_fee(
                store,
                passenger_id=passenger["id"],
                trip=trip,
                request_doc=req_before,
            )
    return updated


async def complete_trip(
    store: StoreProtocol,
    driver: dict[str, Any],
    trip_id: str,
) -> dict[str, Any]:
    """Mark a trip completed and credit savings/CO2 impact atomically via WriteBatch."""
    trip = await store.get_doc("trips", trip_id)
    if trip is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trip not found")
    if trip.get("driver_id") != driver["id"]:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not the trip driver")
    if trip.get("status") == "cancelled":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cancelled trip cannot complete")
    if trip.get("status") == "completed":
        return trip

    reqs = await store.query_eq("ride_requests", "trip_id", trip_id)
    confirmed = [r for r in reqs if r.get("status") == "confirmed"]
    now_iso = utc_now_iso()

    operations: list[dict[str, Any]] = [
        {"op": "update", "collection": "trips", "doc_id": trip_id, "fields": {"status": "completed"}}
    ]
    total_campus_saved = 0.0
    total_campus_co2 = 0.0
    trip_co2 = float(trip.get("estimated_co2_kg", 2.4))
    trip_dist = float(trip.get("estimated_distance_km", 16.5))

    for req in confirmed:
        operations.append(
            {
                "op": "update",
                "collection": "ride_requests",
                "doc_id": req["id"],
                "fields": {"status": "completed"},
            }
        )
        operations.append(
            {
                "op": "increment",
                "collection": "users",
                "doc_id": req["passenger_id"],
                "increments": {"shared_trips_count": 1},
            }
        )
        saved_amt = float(req.get("estimated_saving_inr", "42.00"))
        total_campus_saved += saved_amt
        total_campus_co2 += trip_co2
        rec_id = str(uuid.uuid4())
        operations.append(
            {
                "op": "set",
                "collection": "impact_records",
                "doc_id": rec_id,
                "data": {
                    "id": rec_id,
                    "user_id": req["passenger_id"],
                    "trip_id": trip_id,
                    "ride_request_id": req["id"],
                    "amount_saved_inr": str(req.get("estimated_saving_inr", "42.00")),
                    "co2_avoided_kg": trip_co2,
                    "distance_avoided_km": trip_dist,
                    "seats_shared": 1,
                    "recorded_at": now_iso,
                },
            }
        )

    if confirmed:
        operations.append(
            {
                "op": "increment",
                "collection": "users",
                "doc_id": driver["id"],
                "increments": {"shared_trips_count": 1},
            }
        )
        driver_saving = Decimal(str(trip.get("estimated_saving_inr", "42.00"))) * len(confirmed)
        driver_co2 = round(trip_co2 * len(confirmed), 2)
        total_campus_saved += float(driver_saving)
        total_campus_co2 += driver_co2
        rec_id = str(uuid.uuid4())
        operations.append(
            {
                "op": "set",
                "collection": "impact_records",
                "doc_id": rec_id,
                "data": {
                    "id": rec_id,
                    "user_id": driver["id"],
                    "trip_id": trip_id,
                    "ride_request_id": None,
                    "amount_saved_inr": str(driver_saving),
                    "co2_avoided_kg": driver_co2,
                    "distance_avoided_km": trip_dist,
                    "seats_shared": len(confirmed),
                    "recorded_at": now_iso,
                },
            }
        )

        campus_name = driver.get("campus_name", "RBU Campus")
        stats_id = campus_stats_doc_id(campus_name)
        operations.append(
            {
                "op": "increment",
                "collection": "community_stats",
                "doc_id": stats_id,
                "increments": {
                    "total_saved_inr": round(total_campus_saved, 2),
                    "shared_trips": len(confirmed) + 1,
                    "co2_avoided_kg": round(total_campus_co2, 2),
                },
                "defaults": {"campus_name": campus_name},
            }
        )
        public_stats_cache.delete(f"community:{campus_name}")

    await store.commit_batch(operations)
    return {**trip, "status": "completed"}


def _trip_to_timeline_item(
    trip: dict[str, Any],
    *,
    driver: dict[str, Any],
    trip_requests: list[dict[str, Any]],
    users_by_id: dict[str, dict[str, Any]],
    role: str,
    user_request: dict[str, Any] | None = None,
    has_feedback: bool = False,
) -> TripTimelineItem:
    passengers: list[PassengerChip] = []
    for req in trip_requests:
        if req.get("status") not in ("confirmed", "requested", "completed"):
            continue
        user_doc = users_by_id.get(req["passenger_id"], {})
        summary = req.get("passenger_summary") or {}
        p = {**summary, **{k: v for k, v in user_doc.items() if v is not None}}
        if p.get("id"):
            passengers.append(
                PassengerChip(
                    id=p["id"],
                    full_name=p["full_name"],
                    initials=p["initials"],
                    status=req["status"],
                    email=p.get("email"),
                    phone=p.get("phone"),
                    profile_picture=p.get("profile_picture"),
                    seats_requested=int(req.get("seats_requested", 1)),
                    pickup_name=req.get("pickup_name"),
                )
            )

    return TripTimelineItem(
        id=trip["id"],
        role=role,
        driver=build_driver_summary(driver),
        origin_name=trip["origin_name"],
        origin_landmark=trip.get("origin_landmark", ""),
        destination_name=trip["destination_name"],
        destination_gate=trip.get("destination_gate", "Main Gate"),
        departure_at=parse_dt(trip["departure_at"]),
        total_seats=int(trip["total_seats"]),
        available_seats=int(trip["available_seats"]),
        max_detour_km=float(trip.get("max_detour_km", 2.0)),
        pickup_flexibility_min=int(trip.get("pickup_flexibility_min", 15)),
        vehicle_type=trip.get("vehicle_type", "car"),
        has_ac=bool(trip.get("has_ac", True)),
        is_paused=bool(trip.get("is_paused", False)),
        fare_inr=Decimal(str(trip.get("fare_inr") or "50.00")),
        pricing_breakdown=(
            PricingBreakdownOut(**trip["pricing_breakdown"])
            if isinstance(trip.get("pricing_breakdown"), dict)
            else None
        ),
        distance_traveled_km=float(trip.get("distance_traveled_km", 0.0)),
        status=trip["status"],
        request_id=user_request["id"] if user_request else None,
        request_status=user_request["status"] if user_request else None,
        pickup_name=user_request.get("pickup_name") if user_request else None,
        dropoff_name=user_request.get("dropoff_name") if user_request else None,
        seats_requested=int(user_request.get("seats_requested") or 1) if user_request else 1,
        total_fare_inr=(
            Decimal(str(user_request.get("total_fare_inr") or trip.get("fare_inr") or "50.00"))
            if user_request
            else None
        ),
        has_feedback=has_feedback,
        match_score=user_request.get("match_score") if user_request else None,
        estimated_saving_inr=Decimal(
            str(
                (user_request.get("estimated_saving_inr") if user_request else None)
                or trip.get("estimated_saving_inr")
                or "42.00"
            )
        ),
        estimated_co2_kg=float(trip.get("estimated_co2_kg", 2.4)),
        created_at=parse_dt(trip["created_at"]) if trip.get("created_at") else None,
        passengers=passengers,
    )


async def list_my_trips(store: StoreProtocol, user: dict[str, Any]) -> TripsListResponse:
    """Fetch upcoming, active, completed, and cancelled trips without composite-index failure."""
    driver_trips = await store.query_eq("trips", "driver_id", user["id"])
    driver_trips.sort(key=lambda t: parse_dt(t["departure_at"]), reverse=True)
    driver_trips = driver_trips[:30]

    passenger_reqs = await store.query_eq("ride_requests", "passenger_id", user["id"])
    passenger_reqs.sort(key=lambda r: parse_dt(r["created_at"]), reverse=True)
    passenger_reqs = passenger_reqs[:30]

    passenger_trip_ids = [
        r["trip_id"] for r in passenger_reqs if r.get("status") != "reassigned"
    ]
    fetched_trips = await store.get_docs_batch("trips", passenger_trip_ids)
    trips_by_id = {**fetched_trips, **{t["id"]: t for t in driver_trips}}

    # Fetch requests for driver's trips (for passenger chips and seat counts)
    reqs_by_trip: dict[str, list[dict[str, Any]]] = {}
    driver_trip_ids = [t["id"] for t in driver_trips]
    for tid in driver_trip_ids[:20]:
        reqs_by_trip[tid] = await store.query_eq("ride_requests", "trip_id", tid)

    # Batch-fetch user docs when embedded summaries are absent or lack contact/vehicle fields
    missing_user_ids: list[str] = []
    for trip in trips_by_id.values():
        ds = trip.get("driver_summary") or {}
        if trip.get("driver_id") != user["id"] and (
            not ds or (ds.get("email") is None and ds.get("phone") is None)
        ):
            missing_user_ids.append(trip["driver_id"])
    for req_list in reqs_by_trip.values():
        for r in req_list:
            ps = r.get("passenger_summary") or {}
            if not ps or (ps.get("email") is None and ps.get("phone") is None):
                missing_user_ids.append(r["passenger_id"])
    users_by_id = await store.get_docs_batch("users", list(set(missing_user_ids)))
    users_by_id[user["id"]] = user

    # Check which completed passenger trips already have feedback from this user
    my_feedbacks = await store.query_eq("feedback", "passenger_id", user["id"])
    rated_trip_ids = {f["trip_id"] for f in my_feedbacks}

    items: list[TripTimelineItem] = []
    seen_trip_ids: set[str] = set()

    for trip in driver_trips:
        seen_trip_ids.add(trip["id"])
        live_driver = users_by_id.get(trip["driver_id"], user)
        driver = {**(trip.get("driver_summary") or {}), **live_driver}
        items.append(
            _trip_to_timeline_item(
                trip,
                driver=driver,
                trip_requests=reqs_by_trip.get(trip["id"], []),
                users_by_id=users_by_id,
                role="driver",
            )
        )

    for req in passenger_reqs:
        trip_id = req["trip_id"]
        if trip_id in seen_trip_ids or req.get("status") == "reassigned":
            continue
        trip = trips_by_id.get(trip_id)
        if trip is None:
            continue
        live_driver = users_by_id.get(trip["driver_id"]) or {}
        driver = {**(trip.get("driver_summary") or {}), **live_driver}
        if not driver.get("id"):
            continue
        items.append(
            _trip_to_timeline_item(
                trip,
                driver=driver,
                trip_requests=reqs_by_trip.get(trip_id, []),
                users_by_id=users_by_id,
                role="passenger",
                user_request=req,
                has_feedback=trip_id in rated_trip_ids,
            )
        )

    return TripsListResponse(
        upcoming=[
            i
            for i in items
            if i.status == "upcoming" and i.request_status not in ("declined", "cancelled")
        ],
        active=[
            i
            for i in items
            if i.status == "active" and i.request_status not in ("declined", "cancelled")
        ],
        completed=[
            i
            for i in items
            if i.status == "completed" and i.request_status not in ("declined", "cancelled")
        ],
        cancelled=[
            i
            for i in items
            if i.status == "cancelled" or i.request_status in ("declined", "cancelled")
        ],
    )


async def list_incoming_requests(
    store: StoreProtocol,
    driver: dict[str, Any],
) -> IncomingRequestsResponse:
    """Fetch offered trips driven by the user and their incoming passenger requests."""
    driver_trips = [
        t
        for t in await store.query_eq("trips", "driver_id", driver["id"])
        if t.get("status") in ("upcoming", "active")
    ]
    driver_trips.sort(key=lambda t: parse_dt(t["departure_at"]))

    reqs_by_trip: dict[str, list[dict[str, Any]]] = {}
    missing_passenger_ids: list[str] = []
    for trip in driver_trips:
        trip_reqs = await store.query_eq("ride_requests", "trip_id", trip["id"])
        reqs_by_trip[trip["id"]] = trip_reqs
        for req in trip_reqs:
            ps = req.get("passenger_summary") or {}
            if not ps or (ps.get("email") is None and ps.get("phone") is None):
                missing_passenger_ids.append(req["passenger_id"])

    users_by_id = await store.get_docs_batch("users", list(set(missing_passenger_ids)))
    offered_rides: list[TripTimelineItem] = []
    requests: list[IncomingRideRequestItem] = []

    for trip in driver_trips:
        trip_reqs = reqs_by_trip.get(trip["id"], [])
        offered_rides.append(
            _trip_to_timeline_item(
                trip,
                driver=driver,
                trip_requests=trip_reqs,
                users_by_id=users_by_id,
                role="driver",
            )
        )
        for req in trip_reqs:
            if req.get("status") not in ("requested", "confirmed", "declined"):
                continue
            live_passenger = users_by_id.get(req["passenger_id"], {})
            passenger = {**(req.get("passenger_summary") or {}), **live_passenger}
            if not passenger.get("full_name"):
                continue
            requests.append(
                IncomingRideRequestItem(
                    id=req["id"],
                    trip_id=trip["id"],
                    requester_name=passenger["full_name"],
                    requester_initials=passenger["initials"],
                    requester_tone=passenger.get("avatar_tone", "green"),
                    requester_profile_picture=passenger.get("profile_picture"),
                    requester_email=passenger.get("email"),
                    requester_phone=passenger.get("phone"),
                    campus_name=passenger.get("campus_name", "RBU Campus"),
                    shared_trips_count=int(passenger.get("shared_trips_count", 0)),
                    pickup_name=req["pickup_name"],
                    detour_km=float(req.get("detour_km", 1.0)),
                    route_overlap_pct=int(req.get("route_overlap_pct", 90)),
                    match_score=int(req.get("match_score", 90)),
                    seats_requested=int(req.get("seats_requested") or 1),
                    status=req["status"],
                    estimated_saving_inr=Decimal(str(req.get("estimated_saving_inr") or "42.00")),
                    created_at=parse_dt(req["created_at"]),
                )
            )

    requests.sort(key=lambda r: r.created_at, reverse=True)
    return IncomingRequestsResponse(offered_rides=offered_rides, requests=requests)
