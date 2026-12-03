"""Pydantic schemas for users, vehicles, and commute preferences."""

from __future__ import annotations

from datetime import time
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.core.constants import (
    DEFAULT_DEST_LAT,
    DEFAULT_DEST_LNG,
    DEFAULT_ORIGIN_LAT,
    DEFAULT_ORIGIN_LNG,
)


class VehicleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    vehicle_type: str
    label: str
    registration_number: str | None = None
    total_passenger_capacity: int
    has_ac: bool
    is_default: bool


class VehicleCreate(BaseModel):
    vehicle_type: str = Field(pattern="^(car|bike)$")
    label: str = Field(min_length=2, max_length=120)
    registration_number: str | None = Field(default=None, max_length=40)
    total_passenger_capacity: int = Field(ge=1, le=6)
    has_ac: bool = True
    is_default: bool = True


class CommutePreferenceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    default_origin: str
    origin_landmark: str
    origin_lat: float
    origin_lng: float
    default_destination: str
    dest_gate: str
    dest_lat: float
    dest_lng: float
    default_departure_time: time
    max_detour_km: float
    pickup_flexibility_min: int


class CommutePreferenceUpdate(BaseModel):
    default_origin: str = Field(min_length=2, max_length=120)
    origin_landmark: str = Field(default="", max_length=120)
    origin_lat: float = DEFAULT_ORIGIN_LAT
    origin_lng: float = DEFAULT_ORIGIN_LNG
    default_destination: str = Field(min_length=2, max_length=120)
    dest_gate: str = Field(default="Main Gate", max_length=120)
    dest_lat: float = DEFAULT_DEST_LAT
    dest_lng: float = DEFAULT_DEST_LNG
    default_departure_time: time = time(8, 0)
    max_detour_km: float = Field(default=2.0, ge=0.0, le=15.0)
    pickup_flexibility_min: int = Field(default=10, ge=0, le=60)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    firebase_uid: str | None = None
    full_name: str = "Campus Commuter"
    initials: str = "CC"
    email: str | None = None
    phone: str | None = None
    campus_name: str = "RBU Campus"
    home_area: str = "Palampur"
    is_verified: bool = True
    auth_provider: str = "firebase"
    avatar_tone: str = "green"
    profile_picture: str | None = None
    shared_trips_count: int = 0
    department: str | None = None
    academic_year: str | None = None
    bio: str | None = None
    profession: str = "student"
    role: str = "user"
    student_id_number: str | None = None
    student_id_image_path: str | None = None
    student_verification_status: str = "unverified"
    student_rejection_reason: str | None = None
    driving_license_number: str | None = None
    driver_license_image_path: str | None = None
    vehicle_rc_image_path: str | None = None
    driver_verification_status: str = "unverified"
    driver_rejection_reason: str | None = None
    is_suspended: bool = False
    is_banned: bool = False
    suspension_reason: str | None = None
    negative_report_count: int = 0
    rating_avg: float = 0.0
    rating_count: int = 0
    wallet_balance_inr: Decimal = Decimal("0.00")
    pending_dues_inr: Decimal = Decimal("0.00")
    commute_preference: CommutePreferenceOut | None = None
    vehicles: list[VehicleOut] = Field(default_factory=list)


class UserUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    email: str | None = Field(default=None, max_length=255)
    phone: str | None = Field(default=None, max_length=32)
    campus_name: str | None = Field(default=None, min_length=2, max_length=120)
    home_area: str | None = Field(default=None, min_length=2, max_length=120)
    department: str | None = Field(default=None, max_length=120)
    academic_year: str | None = Field(default=None, max_length=40)
    bio: str | None = Field(default=None, max_length=280)
    profession: str | None = Field(default=None, pattern="^(student|faculty|local_driver|driver)$")
    fcm_token: str | None = Field(default=None, max_length=255)


class AdminVerificationDecision(BaseModel):
    decision: str = Field(pattern="^(verified|rejected)$")
    reason: str | None = Field(default=None, max_length=255)


class AdminModerationAction(BaseModel):
    action: str = Field(pattern="^(suspend|ban|reinstate)$")
    reason: str | None = Field(default=None, max_length=255)


class AuthSessionRequest(BaseModel):
    full_name: str | None = None
    campus_name: str | None = None
    home_area: str | None = None
