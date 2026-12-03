"""Smart route matching endpoints."""

from datetime import datetime, time, timedelta
from typing import Any

from fastapi import APIRouter, Depends, Query, Request, Response

from app.core.cache import apply_http_cache
from app.core.constants import (
    CAMPUS_TZ,
    DEFAULT_DEST_LAT,
    DEFAULT_DEST_LNG,
    DEFAULT_ORIGIN_LAT,
    DEFAULT_ORIGIN_LNG,
)
from app.core.store import StoreProtocol, get_store
from app.schemas.trip import MatchCardOut
from app.services.auth_service import get_current_user
from app.services.matching_service import search_matches

router = APIRouter(prefix="/matches", tags=["matches"])


@router.get("/search", response_model=list[MatchCardOut])
async def search_commute_matches(
    request: Request,
    response: Response,
    origin: str = Query(default="Palampur"),
    destination: str = Query(default="RBU Campus"),
    origin_lat: float = Query(default=DEFAULT_ORIGIN_LAT),
    origin_lng: float = Query(default=DEFAULT_ORIGIN_LNG),
    dest_lat: float = Query(default=DEFAULT_DEST_LAT),
    dest_lng: float = Query(default=DEFAULT_DEST_LNG),
    departure_at: datetime | None = Query(default=None),
    max_detour_km: float = Query(default=5.0, ge=0.0, le=15.0),
    ac_only: bool = Query(default=False),
    vehicle_type: str | None = Query(default=None),
    show_all: bool = Query(default=False),
    current_user: dict[str, Any] = Depends(get_current_user),
    store: StoreProtocol = Depends(get_store),
) -> Any:
    """Find and rank compatible shared trips along the student's corridor."""
    if departure_at is None:
        now_local = datetime.now(CAMPUS_TZ)
        target_dt = datetime.combine(now_local.date(), time(8, 0), tzinfo=CAMPUS_TZ)
        if target_dt < now_local - timedelta(minutes=30):
            target_dt = target_dt + timedelta(days=1)
    else:
        target_dt = departure_at
    matches = await search_matches(
        store,
        current_user=current_user,
        origin_name=origin,
        destination_name=destination,
        origin_lat=origin_lat,
        origin_lng=origin_lng,
        dest_lat=dest_lat,
        dest_lng=dest_lng,
        target_departure_at=target_dt,
        max_detour_km=max_detour_km,
        ac_only=ac_only,
        vehicle_type=vehicle_type,
        show_all=show_all,
    )
    return apply_http_cache(
        request,
        response,
        matches,
        cache_control="no-store",
    )
