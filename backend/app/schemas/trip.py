"""Pydantic schemas for matching, trips, and ride requests."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.core.constants import (
    DEFAULT_DEST_LAT,
    DEFAULT_DEST_LNG,
    DEFAULT_ORIGIN_LAT,
    DEFAULT_ORIGIN_LNG,
)
from app.schemas.pricing import PricingBreakdownOut, TerrainType, WeatherCondition


class DriverSummary(BaseModel):
    id: str
    full_name: str
    initials: str
    campus_name: str
    is_verified: bool
    avatar_tone: str
    profile_picture: str | None = None
    email: str | None = None
    phone: str | None = None
    driver_verification_status: str = "unverified"
    student_verification_status: str = "unverified"
    vehicle_label: str | None = None
    vehicle_registration: str | None = None
    vehicle_type: str | None = None
    has_ac: bool | None = None
    shared_trips_count: int


class MatchCardOut(BaseModel):
    trip_id: str
    driver: DriverSummary
    origin_name: str
    destination_name: str
    departure_at: datetime
    departure_label: str
    match_score: int
    route_overlap_pct: int
    time_compatibility_pct: int
    time_diff_minutes: int
    detour_km: float
    available_seats: int
    total_seats: int
    has_ac: bool
    vehicle_type: str
    fare_inr: Decimal = Decimal("50.00")
    pricing_breakdown: PricingBreakdownOut | None = None
    estimated_saving_inr: Decimal
    explanation: str
    created_at: datetime | None = None


class TripCreate(BaseModel):
    origin_name: str = Field(min_length=2, max_length=120)
    origin_landmark: str = Field(default="", max_length=120)
    origin_lat: float = DEFAULT_ORIGIN_LAT
    origin_lng: float = DEFAULT_ORIGIN_LNG
    destination_name: str = Field(min_length=2, max_length=120)
    destination_gate: str = Field(default="Main Gate", max_length=120)
    dest_lat: float = DEFAULT_DEST_LAT
    dest_lng: float = DEFAULT_DEST_LNG
    departure_at: datetime
    vehicle_type: str = Field(default="car", pattern="^(car|bike)$")
    total_seats: int = Field(ge=1, le=6)
    max_detour_km: float = Field(default=2.0, ge=0.0, le=15.0)
    pickup_flexibility_min: int = Field(default=10, ge=0, le=60)
    has_ac: bool = True
    terrain_override: TerrainType | None = None
    weather_override: WeatherCondition | None = None
    fare_inr: Decimal | None = Field(default=None, ge=0, le=5000)


class TripProgressUpdate(BaseModel):
    distance_traveled_km: float = Field(ge=0.0, le=500.0)


class PassengerChip(BaseModel):
    id: str
    full_name: str
    initials: str
    status: str
    email: str | None = None
    phone: str | None = None
    profile_picture: str | None = None
    seats_requested: int = 1
    pickup_name: str | None = None


class RideRequestCreate(BaseModel):
    trip_id: str
    pickup_name: str = Field(default="Palampur", max_length=120)
    pickup_lat: float = DEFAULT_ORIGIN_LAT
    pickup_lng: float = DEFAULT_ORIGIN_LNG
    dropoff_name: str = Field(default="RBU Campus", max_length=120)
    seats_requested: int = Field(default=1, ge=1, le=4)


class RideRequestOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    trip_id: str
    passenger_id: str
    pickup_name: str
    dropoff_name: str
    seats_requested: int = 1
    fare_inr: Decimal = Decimal("50.00")
    total_fare_inr: Decimal = Decimal("50.00")
    match_score: int
    route_overlap_pct: int
    time_compatibility_pct: int
    detour_km: float
    estimated_saving_inr: Decimal
    status: str
    reassigned_from_trip_id: str | None = None
    created_at: datetime


class TripTimelineItem(BaseModel):
    id: str
    role: str
    driver: DriverSummary
    origin_name: str
    origin_landmark: str
    destination_name: str
    destination_gate: str
    departure_at: datetime
    total_seats: int
    available_seats: int = 0
    max_detour_km: float = 2.0
    pickup_flexibility_min: int = 15
    vehicle_type: str = "car"
    has_ac: bool = True
    fare_inr: Decimal = Decimal("50.00")
    pricing_breakdown: PricingBreakdownOut | None = None
    distance_traveled_km: float = 0.0
    is_paused: bool = False
    status: str
    request_id: str | None = None
    request_status: str | None = None
    pickup_name: str | None = None
    dropoff_name: str | None = None
    seats_requested: int = 1
    total_fare_inr: Decimal | None = None
    has_feedback: bool = False
    match_score: int | None = None
    estimated_saving_inr: Decimal
    estimated_co2_kg: float
    created_at: datetime | None = None
    passengers: list[PassengerChip] = Field(default_factory=list)


class TripsListResponse(BaseModel):
    upcoming: list[TripTimelineItem]
    active: list[TripTimelineItem]
    completed: list[TripTimelineItem]
    cancelled: list[TripTimelineItem]


class IncomingRideRequestItem(BaseModel):
    id: str
    trip_id: str
    requester_name: str
    requester_initials: str
    requester_tone: str
    requester_profile_picture: str | None = None
    requester_email: str | None = None
    requester_phone: str | None = None
    campus_name: str
    shared_trips_count: int
    pickup_name: str
    detour_km: float
    route_overlap_pct: int
    match_score: int
    seats_requested: int = 1
    status: str
    estimated_saving_inr: Decimal
    created_at: datetime


class IncomingRequestsResponse(BaseModel):
    offered_rides: list[TripTimelineItem]
    requests: list[IncomingRideRequestItem]
