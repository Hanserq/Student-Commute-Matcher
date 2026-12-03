"""Idempotent demo data seeder for Cloud Firestore / MemoryStore."""

from __future__ import annotations

import asyncio
import uuid
from datetime import UTC, datetime, time, timedelta
from decimal import Decimal

from app.core.constants import (
    CAMPUS_TZ,
    DEFAULT_DEST_LAT,
    DEFAULT_DEST_LNG,
    DEFAULT_ORIGIN_LAT,
    DEFAULT_ORIGIN_LNG,
)
from app.core.store import FirestoreStore, StoreProtocol, utc_now_iso
from app.services.auth_service import default_commute_preference
from app.services.trip_service import (
    build_driver_summary_dict,
    build_passenger_summary_dict,
    campus_stats_doc_id,
)


async def seed_demo_data(store: StoreProtocol) -> None:
    """Populate realistic RBU Palampur demo users, trips, requests, rebalance, and impact."""
    existing = await store.query_eq("users", "email", "aditya.sharma@rbu.ac.in")
    if existing:
        return

    now = datetime.now(UTC)
    now_local = datetime.now(CAMPUS_TZ)
    today_8am = datetime.combine(now_local.date(), time(8, 0), tzinfo=CAMPUS_TZ)
    if today_8am < now_local - timedelta(minutes=30):
        today_8am = today_8am + timedelta(days=1)

    aditya_id = str(uuid.uuid4())
    aman_id = str(uuid.uuid4())
    neha_id = str(uuid.uuid4())
    arjun_id = str(uuid.uuid4())
    rohan_id = str(uuid.uuid4())

    now_iso = utc_now_iso()

    users = [
        {
            "id": aditya_id,
            "firebase_uid": "dev-google-aditya.sharma@rbu.ac.in",
            "full_name": "Aditya Sharma",
            "initials": "AS",
            "email": "aditya.sharma@rbu.ac.in",
            "phone": "+919876543210",
            "campus_name": "RBU Campus",
            "home_area": "Palampur",
            "department": "B.Tech CSE",
            "academic_year": "3rd Year",
            "bio": None,
            "is_verified": True,
            "role": "admin",
            "student_id_number": "RBU2023CS014",
            "student_id_image_path": None,
            "student_verification_status": "verified",
            "student_rejection_reason": None,
            "driving_license_number": "HP37-20230014821",
            "driver_license_image_path": None,
            "vehicle_rc_image_path": None,
            "driver_verification_status": "verified",
            "driver_rejection_reason": None,
            "is_suspended": False,
            "is_banned": False,
            "suspension_reason": None,
            "negative_report_count": 0,
            "rating_avg": 4.8,
            "rating_count": 6,
            "auth_provider": "google",
            "avatar_tone": "green",
            "shared_trips_count": 18,
            "fcm_token": None,
            "commute_preference": default_commute_preference("Palampur", "RBU Campus"),
            "vehicles": [],
            "created_at": now_iso,
        },
        {
            "id": aman_id,
            "firebase_uid": "seed-aman-sharma",
            "full_name": "Aman Sharma",
            "initials": "AS",
            "email": "aman.sharma@rbu.ac.in",
            "phone": None,
            "campus_name": "RBU Campus",
            "home_area": "Palampur",
            "department": "B.Tech ECE",
            "academic_year": "4th Year",
            "bio": None,
            "is_verified": True,
            "role": "user",
            "student_id_number": "RBU2022EC008",
            "student_id_image_path": None,
            "student_verification_status": "verified",
            "student_rejection_reason": None,
            "driving_license_number": "HP37-20210099312",
            "driver_license_image_path": None,
            "vehicle_rc_image_path": None,
            "driver_verification_status": "verified",
            "driver_rejection_reason": None,
            "is_suspended": False,
            "is_banned": False,
            "suspension_reason": None,
            "negative_report_count": 0,
            "rating_avg": 4.9,
            "rating_count": 14,
            "auth_provider": "google",
            "avatar_tone": "green",
            "shared_trips_count": 24,
            "fcm_token": None,
            "commute_preference": default_commute_preference("Palampur", "RBU Campus"),
            "vehicles": [
                {
                    "id": str(uuid.uuid4()),
                    "vehicle_type": "car",
                    "label": "Swift Dzire",
                    "registration_number": "HP 37 A 1234",
                    "total_passenger_capacity": 3,
                    "has_ac": True,
                    "is_default": True,
                }
            ],
            "created_at": now_iso,
        },
        {
            "id": neha_id,
            "firebase_uid": "seed-neha-kapoor",
            "full_name": "Neha Kapoor",
            "initials": "NK",
            "email": "neha.kapoor@rbu.ac.in",
            "phone": None,
            "campus_name": "RBU Campus",
            "home_area": "Palampur",
            "department": "MBA",
            "academic_year": "2nd Year",
            "bio": None,
            "is_verified": True,
            "role": "user",
            "student_id_number": "RBU2024MB022",
            "student_id_image_path": None,
            "student_verification_status": "verified",
            "student_rejection_reason": None,
            "driving_license_number": "HP37-20220045110",
            "driver_license_image_path": None,
            "vehicle_rc_image_path": None,
            "driver_verification_status": "verified",
            "driver_rejection_reason": None,
            "is_suspended": False,
            "is_banned": False,
            "suspension_reason": None,
            "negative_report_count": 0,
            "rating_avg": 4.8,
            "rating_count": 11,
            "auth_provider": "google",
            "avatar_tone": "sand",
            "shared_trips_count": 19,
            "fcm_token": None,
            "commute_preference": default_commute_preference("Palampur", "RBU Campus"),
            "vehicles": [],
            "created_at": now_iso,
        },
        {
            "id": arjun_id,
            "firebase_uid": "seed-arjun-mehta",
            "full_name": "Arjun Mehta",
            "initials": "AM",
            "email": "arjun.mehta@rbu.ac.in",
            "phone": None,
            "campus_name": "RBU Campus",
            "home_area": "Palampur",
            "department": "B.Tech ME",
            "academic_year": "3rd Year",
            "bio": None,
            "is_verified": True,
            "role": "user",
            "student_id_number": "RBU2023ME041",
            "student_id_image_path": None,
            "student_verification_status": "verified",
            "student_rejection_reason": None,
            "driving_license_number": "HP37-20220077845",
            "driver_license_image_path": None,
            "vehicle_rc_image_path": None,
            "driver_verification_status": "verified",
            "driver_rejection_reason": None,
            "is_suspended": False,
            "is_banned": False,
            "suspension_reason": None,
            "negative_report_count": 0,
            "rating_avg": 4.7,
            "rating_count": 9,
            "auth_provider": "google",
            "avatar_tone": "blue",
            "shared_trips_count": 15,
            "fcm_token": None,
            "commute_preference": default_commute_preference("Palampur", "RBU Campus"),
            "vehicles": [],
            "created_at": now_iso,
        },
        {
            "id": rohan_id,
            "firebase_uid": "seed-rohan-kapoor",
            "full_name": "Rohan Kapoor",
            "initials": "RK",
            "email": "rohan.kapoor@rbu.ac.in",
            "phone": None,
            "campus_name": "RBU Campus",
            "home_area": "Palampur",
            "department": "B.Sc IT",
            "academic_year": "2nd Year",
            "bio": None,
            "is_verified": True,
            "role": "user",
            "student_id_number": "RBU2024IT019",
            "student_id_image_path": None,
            "student_verification_status": "verified",
            "student_rejection_reason": None,
            "driving_license_number": None,
            "driver_license_image_path": None,
            "vehicle_rc_image_path": None,
            "driver_verification_status": "unverified",
            "driver_rejection_reason": None,
            "is_suspended": False,
            "is_banned": False,
            "suspension_reason": None,
            "negative_report_count": 0,
            "rating_avg": 0.0,
            "rating_count": 0,
            "auth_provider": "phone",
            "avatar_tone": "sand",
            "shared_trips_count": 12,
            "fcm_token": None,
            "commute_preference": default_commute_preference("Palampur", "RBU Campus"),
            "vehicles": [],
            "created_at": now_iso,
        },
    ]
    users_by_id = {u["id"]: u for u in users}
    for u in users:
        u.setdefault(
            "wallet_balance_inr",
            "500.00" if u.get("driver_verification_status") == "verified" else "0.00",
        )
        u.setdefault("pending_dues_inr", "0.00")
        await store.set_doc("users", u["id"], u)

    aman_trip_id = str(uuid.uuid4())
    neha_trip_id = str(uuid.uuid4())
    arjun_trip_id = str(uuid.uuid4())
    completed_trip_id = str(uuid.uuid4())
    cancelled_trip_id = str(uuid.uuid4())
    aditya_evening_trip_id = str(uuid.uuid4())

    trips = [
        {
            "id": aman_trip_id,
            "driver_id": aman_id,
            "origin_name": "Palampur",
            "origin_landmark": "Neugal Café pickup",
            "origin_lat": 32.1109,
            "origin_lng": 76.5363,
            "destination_name": "RBU Campus",
            "destination_gate": "Main Gate",
            "dest_lat": 32.1850,
            "dest_lng": 76.3950,
            "route_waypoints": [],
            "departure_at": (today_8am + timedelta(minutes=5)).isoformat(),
            "total_seats": 3,
            "available_seats": 2,
            "max_detour_km": 2.0,
            "pickup_flexibility_min": 15,
            "has_ac": True,
            "vehicle_type": "car",
            "estimated_distance_km": 16.5,
            "estimated_saving_inr": "42.00",
            "estimated_co2_kg": 2.4,
            "status": "upcoming",
            "created_at": (now - timedelta(minutes=18)).isoformat(),
        },
        {
            "id": neha_trip_id,
            "driver_id": neha_id,
            "origin_name": "Palampur",
            "origin_landmark": "Bus Stand",
            "origin_lat": 32.1140,
            "origin_lng": 76.5320,
            "destination_name": "RBU Campus",
            "destination_gate": "North Gate",
            "dest_lat": 32.1850,
            "dest_lng": 76.3950,
            "route_waypoints": [],
            "departure_at": (today_8am + timedelta(minutes=10)).isoformat(),
            "total_seats": 3,
            "available_seats": 2,
            "max_detour_km": 2.5,
            "pickup_flexibility_min": 15,
            "has_ac": True,
            "vehicle_type": "car",
            "estimated_distance_km": 16.0,
            "estimated_saving_inr": "38.00",
            "estimated_co2_kg": 2.2,
            "status": "upcoming",
            "created_at": (now - timedelta(minutes=42)).isoformat(),
        },
        {
            "id": arjun_trip_id,
            "driver_id": arjun_id,
            "origin_name": "Palampur",
            "origin_landmark": "Holta Chowk",
            "origin_lat": 32.1050,
            "origin_lng": 76.5440,
            "destination_name": "RBU Campus",
            "destination_gate": "Main Gate",
            "dest_lat": 32.1850,
            "dest_lng": 76.3950,
            "route_waypoints": [],
            "departure_at": (today_8am - timedelta(minutes=10)).isoformat(),
            "total_seats": 4,
            "available_seats": 3,
            "max_detour_km": 3.0,
            "pickup_flexibility_min": 20,
            "has_ac": True,
            "vehicle_type": "car",
            "estimated_distance_km": 17.2,
            "estimated_saving_inr": "35.00",
            "estimated_co2_kg": 2.1,
            "status": "upcoming",
            "created_at": (now - timedelta(hours=2)).isoformat(),
        },
        {
            "id": completed_trip_id,
            "driver_id": aman_id,
            "origin_name": "Palampur",
            "origin_landmark": "Neugal Café",
            "origin_lat": 32.1109,
            "origin_lng": 76.5363,
            "destination_name": "RBU Campus",
            "destination_gate": "Main Gate",
            "dest_lat": 32.1850,
            "dest_lng": 76.3950,
            "route_waypoints": [],
            "departure_at": (now - timedelta(days=4)).isoformat(),
            "total_seats": 3,
            "available_seats": 1,
            "max_detour_km": 2.0,
            "pickup_flexibility_min": 10,
            "has_ac": True,
            "vehicle_type": "car",
            "estimated_distance_km": 16.5,
            "estimated_saving_inr": "42.00",
            "estimated_co2_kg": 2.4,
            "status": "completed",
            "created_at": now_iso,
        },
        {
            "id": cancelled_trip_id,
            "driver_id": rohan_id,
            "origin_name": "Palampur",
            "origin_landmark": "Civil Lines",
            "origin_lat": 32.1109,
            "origin_lng": 76.5363,
            "destination_name": "RBU Campus",
            "destination_gate": "Main Gate",
            "dest_lat": 32.1850,
            "dest_lng": 76.3950,
            "route_waypoints": [],
            "departure_at": today_8am.isoformat(),
            "total_seats": 3,
            "available_seats": 2,
            "max_detour_km": 2.0,
            "pickup_flexibility_min": 10,
            "has_ac": True,
            "vehicle_type": "car",
            "estimated_distance_km": 16.0,
            "estimated_saving_inr": "40.00",
            "estimated_co2_kg": 2.3,
            "status": "cancelled",
            "created_at": now_iso,
        },
        {
            "id": aditya_evening_trip_id,
            "driver_id": aditya_id,
            "origin_name": "RBU Campus",
            "origin_landmark": "North Gate",
            "origin_lat": 32.1850,
            "origin_lng": 76.3950,
            "destination_name": "Palampur",
            "destination_gate": "Bus Stand",
            "dest_lat": 32.1140,
            "dest_lng": 76.5320,
            "route_waypoints": [],
            "departure_at": (today_8am + timedelta(hours=9, minutes=15)).isoformat(),
            "total_seats": 3,
            "available_seats": 2,
            "max_detour_km": 2.0,
            "pickup_flexibility_min": 15,
            "has_ac": True,
            "vehicle_type": "car",
            "estimated_distance_km": 16.0,
            "estimated_saving_inr": "42.00",
            "estimated_co2_kg": 2.4,
            "status": "upcoming",
            "created_at": (now - timedelta(minutes=25)).isoformat(),
        },
    ]
    for t in trips:
        t["dest_lat"] = DEFAULT_DEST_LAT
        t["dest_lng"] = DEFAULT_DEST_LNG
        t["is_paused"] = False
        if t["driver_id"] in users_by_id:
            t["driver_summary"] = build_driver_summary_dict(users_by_id[t["driver_id"]])
        await store.set_doc("trips", t["id"], t)

    ride_requests = [
        {
            "id": str(uuid.uuid4()),
            "trip_id": aditya_evening_trip_id,
            "passenger_id": rohan_id,
            "pickup_name": "Holta Camp Gate",
            "pickup_lat": 32.1050,
            "pickup_lng": 76.5440,
            "dropoff_name": "Palampur",
            "match_score": 92,
            "route_overlap_pct": 94,
            "time_compatibility_pct": 90,
            "detour_km": 0.7,
            "estimated_saving_inr": "42.00",
            "status": "requested",
            "reassigned_from_trip_id": None,
            "created_at": now_iso,
        },
        {
            "id": str(uuid.uuid4()),
            "trip_id": aditya_evening_trip_id,
            "passenger_id": neha_id,
            "pickup_name": "Maranda Chowk",
            "pickup_lat": 32.1109,
            "pickup_lng": 76.5363,
            "dropoff_name": "Palampur",
            "match_score": 93,
            "route_overlap_pct": 95,
            "time_compatibility_pct": 91,
            "detour_km": 0.5,
            "estimated_saving_inr": "45.00",
            "status": "confirmed",
            "reassigned_from_trip_id": None,
            "created_at": now_iso,
        },
        {
            "id": str(uuid.uuid4()),
            "trip_id": aman_trip_id,
            "passenger_id": aditya_id,
            "pickup_name": "Palampur",
            "pickup_lat": 32.1109,
            "pickup_lng": 76.5363,
            "dropoff_name": "RBU Campus",
            "match_score": 94,
            "route_overlap_pct": 96,
            "time_compatibility_pct": 91,
            "detour_km": 1.2,
            "estimated_saving_inr": "42.00",
            "status": "confirmed",
            "reassigned_from_trip_id": None,
            "created_at": now_iso,
        },
        {
            "id": str(uuid.uuid4()),
            "trip_id": neha_trip_id,
            "passenger_id": aditya_id,
            "pickup_name": "Palampur",
            "pickup_lat": 32.1109,
            "pickup_lng": 76.5363,
            "dropoff_name": "RBU Campus",
            "match_score": 89,
            "route_overlap_pct": 92,
            "time_compatibility_pct": 86,
            "detour_km": 0.8,
            "estimated_saving_inr": "38.00",
            "status": "requested",
            "reassigned_from_trip_id": None,
            "created_at": now_iso,
        },
        {
            "id": str(uuid.uuid4()),
            "trip_id": completed_trip_id,
            "passenger_id": aditya_id,
            "pickup_name": "Palampur",
            "pickup_lat": 32.1109,
            "pickup_lng": 76.5363,
            "dropoff_name": "RBU Campus",
            "match_score": 95,
            "route_overlap_pct": 96,
            "time_compatibility_pct": 94,
            "detour_km": 0.9,
            "estimated_saving_inr": "42.00",
            "status": "completed",
            "reassigned_from_trip_id": None,
            "created_at": now_iso,
        },
    ]
    for req in ride_requests:
        if req["passenger_id"] in users_by_id:
            req["passenger_summary"] = build_passenger_summary_dict(users_by_id[req["passenger_id"]])
        await store.set_doc("ride_requests", req["id"], req)

    weekly_amounts = [
        Decimal("95.00"),
        Decimal("135.00"),
        Decimal("118.00"),
        Decimal("175.00"),
        Decimal("148.00"),
        Decimal("192.00"),
        Decimal("168.00"),
        Decimal("209.00"),
    ]
    for idx, amount in enumerate(weekly_amounts):
        weeks_ago = (len(weekly_amounts) - 1) - idx
        recorded_at = now - timedelta(days=weeks_ago * 7 + 1)
        if idx == len(weekly_amounts) - 1:
            recorded_at = now
        rec_id = str(uuid.uuid4())
        await store.set_doc(
            "impact_records",
            rec_id,
            {
                "id": rec_id,
                "user_id": aditya_id,
                "trip_id": completed_trip_id,
                "ride_request_id": None,
                "amount_saved_inr": str(amount),
                "co2_avoided_kg": 5.25,
                "distance_avoided_km": 10.75,
                "seats_shared": 3 if idx % 2 == 0 else 4,
                "recorded_at": recorded_at.isoformat(),
            },
        )

    event_id = str(uuid.uuid4())
    await store.set_doc(
        "rebalance_events",
        event_id,
        {
            "id": event_id,
            "cancelled_trip_id": cancelled_trip_id,
            "passenger_id": aditya_id,
            "selected_trip_id": None,
            "candidate_snapshots": [
                {
                    "trip_id": neha_trip_id,
                    "driver_name": "Neha Kapoor",
                    "driver_initials": "NK",
                    "avatar_tone": "sand",
                    "vehicle_type": "car",
                    "departure_at": (today_8am + timedelta(minutes=10)).isoformat(),
                    "departure_label": "8:10 AM",
                    "available_seats": 2,
                    "match_score": 92,
                    "detour_km": 1.0,
                },
                {
                    "trip_id": arjun_trip_id,
                    "driver_name": "Arjun Mehta",
                    "driver_initials": "AM",
                    "avatar_tone": "blue",
                    "vehicle_type": "car",
                    "departure_at": (today_8am - timedelta(minutes=10)).isoformat(),
                    "departure_label": "7:50 AM",
                    "available_seats": 3,
                    "match_score": 87,
                    "detour_km": 1.6,
                },
            ],
            "total_affected_passengers": 3,
            "reassigned_passengers": 1,
            "status": "pending",
            "created_at": now_iso,
        },
    )

    await store.set_doc(
        "community_stats",
        campus_stats_doc_id("RBU Campus"),
        {
            "id": campus_stats_doc_id("RBU Campus"),
            "campus_name": "RBU Campus",
            "total_saved_inr": float(sum(weekly_amounts)),
            "shared_trips": len(weekly_amounts),
            "co2_avoided_kg": round(len(weekly_amounts) * 5.25, 2),
        },
    )

    notif_id = str(uuid.uuid4())
    await store.set_doc(
        "notifications",
        notif_id,
        {
            "id": notif_id,
            "user_id": aditya_id,
            "kind": "rebalance",
            "title": "Your driver cancelled",
            "body": "CommuteX found 2 alternate trips with available capacity along your route.",
            "payload": {"rebalance_event_id": event_id, "cancelled_trip_id": cancelled_trip_id},
            "is_read": False,
            "created_at": now_iso,
        },
    )


async def main() -> None:
    store = FirestoreStore()
    await seed_demo_data(store)
    print("Seeded CommuteX demo data into Cloud Firestore.")


if __name__ == "__main__":
    asyncio.run(main())
