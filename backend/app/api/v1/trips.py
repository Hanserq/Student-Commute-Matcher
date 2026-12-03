"""Trip offering, timeline, completion, and disruption-triggering cancellation endpoints."""

from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, Request, Response, status

from app.core.cache import apply_http_cache
from app.core.store import StoreProtocol, get_store, parse_dt
from app.schemas.pricing import PricingBreakdownOut
from app.schemas.rebalance import RebalanceEventOut
from app.schemas.trip import TripCreate, TripProgressUpdate, TripsListResponse, TripTimelineItem
from app.services.auth_service import get_current_user
from app.services.rebalance_service import cancel_trip_and_rebalance
from app.services.trip_service import (
    build_driver_summary,
    complete_trip,
    create_trip,
    list_my_trips,
    start_trip,
    toggle_trip_pause,
    update_trip_progress,
)

router = APIRouter(prefix="/trips", tags=["trips"])


@router.post("", response_model=TripTimelineItem, status_code=status.HTTP_201_CREATED)
async def publish_trip(
    payload: TripCreate,
    current_user: dict[str, Any] = Depends(get_current_user),
    store: StoreProtocol = Depends(get_store),
) -> TripTimelineItem:
    """Publish a new offered commute trip from the 4-step OfferDrawer."""
    trip = await create_trip(store, current_user, payload)
    return TripTimelineItem(
        id=trip["id"],
        role="driver",
        driver=build_driver_summary(current_user),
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
        fare_inr=Decimal(str(trip.get("fare_inr", "50.00"))),
        pricing_breakdown=(
            PricingBreakdownOut(**trip["pricing_breakdown"])
            if isinstance(trip.get("pricing_breakdown"), dict)
            else None
        ),
        distance_traveled_km=float(trip.get("distance_traveled_km", 0.0)),
        status=trip["status"],
        estimated_saving_inr=Decimal(str(trip["estimated_saving_inr"])),
        estimated_co2_kg=float(trip["estimated_co2_kg"]),
        created_at=parse_dt(trip["created_at"]) if trip.get("created_at") else None,
        passengers=[],
    )


@router.get("/my", response_model=TripsListResponse)
async def get_my_trips(
    request: Request,
    response: Response,
    current_user: dict[str, Any] = Depends(get_current_user),
    store: StoreProtocol = Depends(get_store),
) -> Any:
    """Return upcoming, active, completed, and cancelled trips for the signed-in student."""
    data = await list_my_trips(store, current_user)
    return apply_http_cache(
        request,
        response,
        data,
        cache_control="no-store",
    )


@router.post("/{trip_id}/start")
async def mark_trip_started(
    trip_id: str,
    current_user: dict[str, Any] = Depends(get_current_user),
    store: StoreProtocol = Depends(get_store),
) -> dict[str, str]:
    """Transition an upcoming trip to active."""
    trip = await start_trip(store, current_user, trip_id)
    return {"id": trip["id"], "status": trip["status"]}


@router.post("/{trip_id}/pause")
async def pause_or_resume_trip(
    trip_id: str,
    current_user: dict[str, Any] = Depends(get_current_user),
    store: StoreProtocol = Depends(get_store),
) -> dict[str, Any]:
    """Pause or resume new bookings on an offered trip."""
    trip = await toggle_trip_pause(store, current_user, trip_id)
    return {"id": trip["id"], "is_paused": bool(trip.get("is_paused", False))}


@router.post("/{trip_id}/complete")
async def mark_trip_completed(
    trip_id: str,
    current_user: dict[str, Any] = Depends(get_current_user),
    store: StoreProtocol = Depends(get_store),
) -> dict[str, str]:
    """Mark an offered trip as completed and credit savings/CO2 impact."""
    trip = await complete_trip(store, current_user, trip_id)
    return {"id": trip["id"], "status": trip["status"]}


@router.post("/{trip_id}/progress")
async def record_trip_progress(
    trip_id: str,
    payload: TripProgressUpdate,
    current_user: dict[str, Any] = Depends(get_current_user),
    store: StoreProtocol = Depends(get_store),
) -> dict[str, Any]:
    """Record distance traveled by the driver on an active or upcoming trip."""
    trip = await update_trip_progress(store, current_user, trip_id, payload)
    return {
        "id": trip["id"],
        "status": trip["status"],
        "distance_traveled_km": float(trip.get("distance_traveled_km", 0.0)),
    }


@router.post("/{trip_id}/cancel", response_model=list[RebalanceEventOut])
async def cancel_trip(
    trip_id: str,
    current_user: dict[str, Any] = Depends(get_current_user),
    store: StoreProtocol = Depends(get_store),
) -> list[RebalanceEventOut]:
    """Cancel a trip as driver and automatically trigger passenger rebalancing."""
    return await cancel_trip_and_rebalance(store, current_user, trip_id)
