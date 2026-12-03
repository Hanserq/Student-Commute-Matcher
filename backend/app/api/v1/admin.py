"""Admin verification, ride/booking management, overview stats, and moderation endpoints."""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.api.v1.feedback import list_driver_feedback_items
from app.core.store import StoreProtocol, get_store, parse_dt, utc_now_iso
from app.schemas.admin import (
    AdminActivityItem,
    AdminBookingOut,
    AdminBookingUpdate,
    AdminFeedbackItemOut,
    AdminOverviewOut,
    AdminTripOut,
    AdminTripUpdate,
)
from app.schemas.feedback import FeedbackOut
from app.schemas.user import AdminModerationAction, AdminVerificationDecision, UserOut
from app.schemas.wallet import (
    AdminWalletAdjustRequest,
    AdminWalletOverviewOut,
    AdminWalletUserOut,
)
from app.services.auth_service import apply_effective_role, require_admin
from app.services.wallet_service import admin_adjust_user_wallet, admin_wallet_overview

router = APIRouter(prefix="/admin", tags=["admin"])


async def _get_target_user(store: StoreProtocol, user_id: str) -> dict[str, Any]:
    user = await store.get_doc("users", user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    return user


async def _notify_user(
    store: StoreProtocol,
    *,
    user_id: str,
    kind: str,
    title: str,
    body: str,
) -> None:
    notif_id = str(uuid.uuid4())
    await store.set_doc(
        "notifications",
        notif_id,
        {
            "id": notif_id,
            "user_id": user_id,
            "kind": kind,
            "title": title,
            "body": body,
            "payload": {},
            "is_read": False,
            "created_at": utc_now_iso(),
        },
    )


@router.get("/overview", response_model=AdminOverviewOut)
async def admin_overview(
    _admin_user: dict[str, Any] = Depends(require_admin),
    store: StoreProtocol = Depends(get_store),
) -> AdminOverviewOut:
    """Return real-time platform statistics and recent activity from the database."""
    users = await store.list_all("users")
    trips = await store.list_all("trips")
    feedbacks = await store.list_all("feedback")
    ride_requests = await store.list_all("ride_requests")
    wallet_txs = await store.list_all("wallet_transactions")

    users_by_id = {u["id"]: u for u in users}
    trips_by_id = {t["id"]: t for t in trips}

    pending_verifications = sum(
        1
        for u in users
        if u.get("student_verification_status") == "pending"
        or u.get("driver_verification_status") == "pending"
    )
    verified_drivers = sum(
        1
        for u in users
        if u.get("driver_verification_status") == "verified"
        and not u.get("is_suspended")
        and not u.get("is_banned")
    )
    flagged_drivers = sum(1 for u in users if int(u.get("negative_report_count", 0)) >= 10)
    suspended_or_banned = sum(1 for u in users if u.get("is_suspended") or u.get("is_banned"))

    upcoming_trips = sum(1 for t in trips if t.get("status") == "upcoming")
    active_trips = sum(1 for t in trips if t.get("status") == "active")
    completed_trips = sum(1 for t in trips if t.get("status") == "completed")
    cancelled_trips = sum(1 for t in trips if t.get("status") == "cancelled")

    confirmed_bookings = sum(1 for r in ride_requests if r.get("status") == "confirmed")
    pending_bookings = sum(1 for r in ride_requests if r.get("status") == "requested")
    total_fare_volume = sum(
        Decimal(str(r.get("total_fare_inr", r.get("fare_inr", "50.00"))))
        for r in ride_requests
        if r.get("status") in {"confirmed", "completed"}
    )

    neg_reports = sum(1 for f in feedbacks if f.get("is_negative_report"))
    avg_rating = (
        round(sum(int(f.get("rating", 5)) for f in feedbacks) / len(feedbacks), 2)
        if feedbacks
        else 0.0
    )

    activities: list[AdminActivityItem] = []
    for t in trips:
        drv = users_by_id.get(t.get("driver_id", ""))
        activities.append(
            AdminActivityItem(
                id=f"trip-{t['id']}",
                kind="trip",
                title=f"Ride {t.get('status', 'upcoming')}: {t['origin_name']} → {t['destination_name']}",
                subtitle=f"Driver: {drv['full_name'] if drv else 'Unknown'} · ₹{t.get('fare_inr', '50')}/seat",
                timestamp=parse_dt(t.get("created_at") or t["departure_at"]),
            )
        )
    for r in ride_requests:
        pax = users_by_id.get(r.get("passenger_id", ""))
        trip = trips_by_id.get(r.get("trip_id", ""))
        activities.append(
            AdminActivityItem(
                id=f"req-{r['id']}",
                kind="booking",
                title=f"Booking {r.get('status', 'requested')}: {pax['full_name'] if pax else 'Student'}",
                subtitle=(
                    f"{trip['origin_name']} → {trip['destination_name']}"
                    if trip
                    else f"{r.get('pickup_name', '')} → {r.get('dropoff_name', '')}"
                ),
                timestamp=parse_dt(r.get("created_at") or utc_now_iso()),
            )
        )
    for f in feedbacks:
        drv = users_by_id.get(f.get("driver_id", ""))
        activities.append(
            AdminActivityItem(
                id=f"fb-{f['id']}",
                kind="feedback",
                title=f"Review ({f.get('rating', 5)}/5) for {drv['full_name'] if drv else 'Driver'}",
                subtitle=f.get("report_reason") or f.get("comment") or "Passenger rating submitted",
                timestamp=parse_dt(f.get("created_at") or utc_now_iso()),
            )
        )
    activities.sort(key=lambda a: a.timestamp, reverse=True)

    return AdminOverviewOut(
        total_users=len(users),
        pending_verifications=pending_verifications,
        verified_drivers=verified_drivers,
        flagged_drivers=flagged_drivers,
        suspended_or_banned=suspended_or_banned,
        total_trips=len(trips),
        upcoming_trips=upcoming_trips,
        active_trips=active_trips,
        completed_trips=completed_trips,
        cancelled_trips=cancelled_trips,
        total_bookings=len(ride_requests),
        confirmed_bookings=confirmed_bookings,
        pending_bookings=pending_bookings,
        total_feedbacks=len(feedbacks),
        negative_reports=neg_reports,
        average_rating=avg_rating,
        total_fare_volume_inr=total_fare_volume,
        total_wallet_security_inr=sum(
            (max(Decimal("0.00"), Decimal(str(u.get("wallet_balance_inr", "0.00")))) for u in users),
            Decimal("0.00"),
        ),
        total_convenience_fees_inr=sum(
            (
                abs(Decimal(str(t["amount_inr"])))
                for t in wallet_txs
                if t.get("type") in ("cancellation_fee_debit", "passenger_due")
            ),
            Decimal("0.00"),
        ),
        recent_activities=activities[:10],
    )


@router.get("/users", response_model=list[UserOut])
async def admin_list_users(
    filter_by: str = Query("all", pattern="^(all|pending|flagged|verified|suspended)$"),
    q: str = Query("", max_length=120),
    sort_by: str = Query("newest", pattern="^(newest|name|reports|rating)$"),
    limit: int = Query(100, ge=1, le=500),
    _admin_user: dict[str, Any] = Depends(require_admin),
    store: StoreProtocol = Depends(get_store),
) -> list[dict[str, Any]]:
    """List users for admin verification and moderation review with search & sorting."""
    users = await store.list_all("users")

    if filter_by == "pending":
        users = [
            u
            for u in users
            if u.get("student_verification_status") == "pending"
            or u.get("driver_verification_status") == "pending"
        ]
    elif filter_by == "flagged":
        users = [u for u in users if int(u.get("negative_report_count", 0)) >= 10]
    elif filter_by == "verified":
        users = [u for u in users if u.get("driver_verification_status") == "verified"]
    elif filter_by == "suspended":
        users = [u for u in users if u.get("is_suspended") or u.get("is_banned")]

    query = q.strip().lower()
    if query:
        users = [
            u
            for u in users
            if query in str(u.get("full_name", "")).lower()
            or query in str(u.get("email", "")).lower()
            or query in str(u.get("phone", "")).lower()
            or query in str(u.get("student_id_number", "")).lower()
            or query in str(u.get("driving_license_number", "")).lower()
        ]

    if sort_by == "name":
        users.sort(key=lambda u: str(u.get("full_name", "")).lower())
    elif sort_by == "reports":
        users.sort(key=lambda u: int(u.get("negative_report_count", 0)), reverse=True)
    elif sort_by == "rating":
        users.sort(key=lambda u: float(u.get("rating_avg", 0.0)), reverse=True)
    else:
        users.sort(key=lambda u: parse_dt(u.get("created_at") or utc_now_iso()), reverse=True)
    return [apply_effective_role(u) for u in users[:limit]]


@router.post("/users/{user_id}/verify-student", response_model=UserOut)
async def admin_verify_student(
    user_id: str,
    payload: AdminVerificationDecision,
    _admin_user: dict[str, Any] = Depends(require_admin),
    store: StoreProtocol = Depends(get_store),
) -> dict[str, Any]:
    """Approve or reject a user's college student ID verification."""
    await _get_target_user(store, user_id)
    rejection_reason = (
        payload.reason.strip() if payload.decision == "rejected" and payload.reason else None
    )
    updates: dict[str, Any] = {
        "student_verification_status": payload.decision,
        "student_rejection_reason": rejection_reason,
    }
    if payload.decision == "verified":
        updates["is_verified"] = True
    updated = await store.update_doc("users", user_id, updates)

    if payload.decision == "verified":
        driver_ok = updated.get("driver_verification_status") == "verified"
        body = (
            "Your Student ID is verified. You now have full access to offer rides."
            if driver_ok
            else "Your Student ID is verified. Complete Driver Verification to offer rides."
        )
        await _notify_user(
            store,
            user_id=user_id,
            kind="verification",
            title="Student ID approved",
            body=body,
        )
    else:
        await _notify_user(
            store,
            user_id=user_id,
            kind="verification",
            title="Student ID rejected",
            body=rejection_reason or "Please re-upload a clear photo of your college ID card.",
        )

    return apply_effective_role(updated)


@router.post("/users/{user_id}/verify-driver", response_model=UserOut)
async def admin_verify_driver(
    user_id: str,
    payload: AdminVerificationDecision,
    _admin_user: dict[str, Any] = Depends(require_admin),
    store: StoreProtocol = Depends(get_store),
) -> dict[str, Any]:
    """Approve or reject a user's driving licence and vehicle verification."""
    target = await _get_target_user(store, user_id)
    rejection_reason = (
        payload.reason.strip() if payload.decision == "rejected" and payload.reason else None
    )
    updates: dict[str, Any] = {
        "driver_verification_status": payload.decision,
        "driver_rejection_reason": rejection_reason,
    }
    if payload.decision == "verified":
        updates["is_verified"] = True
    updated = await store.update_doc("users", user_id, updates)

    if payload.decision == "verified":
        needs_student = (
            target.get("profession", "student") == "student"
            and updated.get("student_verification_status") != "verified"
        )
        body = (
            "Your driving licence is verified. Once your Student ID is also approved, you can offer rides."
            if needs_student
            else "Your driver verification is approved. You can now offer rides on CommuteX."
        )
        await _notify_user(
            store,
            user_id=user_id,
            kind="verification",
            title="Driver verification approved",
            body=body,
        )
    else:
        await _notify_user(
            store,
            user_id=user_id,
            kind="verification",
            title="Driver verification rejected",
            body=rejection_reason or "Please re-upload a clear driving licence and vehicle details.",
        )

    return apply_effective_role(updated)


@router.get("/users/{user_id}/feedback", response_model=list[FeedbackOut])
async def admin_get_user_feedback(
    user_id: str,
    _admin_user: dict[str, Any] = Depends(require_admin),
    store: StoreProtocol = Depends(get_store),
) -> list[FeedbackOut]:
    """Review all feedback and negative reports for a driver."""
    return await list_driver_feedback_items(store, user_id)


@router.post("/users/{user_id}/moderation", response_model=UserOut)
async def admin_moderate_driver(
    user_id: str,
    payload: AdminModerationAction,
    _admin_user: dict[str, Any] = Depends(require_admin),
    store: StoreProtocol = Depends(get_store),
) -> dict[str, Any]:
    """Suspend, permanently ban, or reinstate a driver account."""
    await _get_target_user(store, user_id)
    if payload.action == "suspend":
        updates = {
            "is_suspended": True,
            "is_banned": False,
            "suspension_reason": payload.reason or "Suspended by admin after negative feedback review.",
        }
    elif payload.action == "ban":
        updates = {
            "is_suspended": True,
            "is_banned": True,
            "suspension_reason": payload.reason or "Banned by admin due to repeated negative feedback.",
        }
    else:
        updates = {
            "is_suspended": False,
            "is_banned": False,
            "suspension_reason": None,
        }
    updated = await store.update_doc("users", user_id, updates)
    return apply_effective_role(updated)


@router.get("/trips", response_model=list[AdminTripOut])
async def admin_list_trips(
    status_filter: str = Query("all", pattern="^(all|upcoming|active|completed|cancelled)$"),
    q: str = Query("", max_length=120),
    _admin_user: dict[str, Any] = Depends(require_admin),
    store: StoreProtocol = Depends(get_store),
) -> list[AdminTripOut]:
    """List all offered rides across the platform for admin monitoring & editing."""
    trips = await store.list_all("trips")
    users_by_id = {u["id"]: u for u in await store.list_all("users")}
    reqs = await store.list_all("ride_requests")

    req_counts: dict[str, int] = {}
    for r in reqs:
        req_counts[r["trip_id"]] = req_counts.get(r["trip_id"], 0) + 1

    if status_filter != "all":
        trips = [t for t in trips if t.get("status") == status_filter]

    query = q.strip().lower()
    out: list[AdminTripOut] = []
    for t in trips:
        drv = users_by_id.get(t.get("driver_id", ""))
        drv_name = drv["full_name"] if drv else "Unknown Driver"
        if query and not (
            query in str(t.get("origin_name", "")).lower()
            or query in str(t.get("destination_name", "")).lower()
            or query in drv_name.lower()
        ):
            continue
        out.append(
            AdminTripOut(
                id=t["id"],
                driver_id=t["driver_id"],
                driver_name=drv_name,
                driver_email=drv.get("email") if drv else None,
                driver_verified=bool(drv and drv.get("driver_verification_status") == "verified"),
                origin_name=t["origin_name"],
                destination_name=t["destination_name"],
                departure_at=parse_dt(t["departure_at"]),
                vehicle_type=t.get("vehicle_type", "car"),
                total_seats=int(t.get("total_seats", 1)),
                available_seats=int(t.get("available_seats", 0)),
                fare_inr=Decimal(str(t.get("fare_inr", "50.00"))),
                has_ac=bool(t.get("has_ac", True)),
                status=t.get("status", "upcoming"),
                bookings_count=req_counts.get(t["id"], 0),
                created_at=parse_dt(t.get("created_at") or t["departure_at"]),
            )
        )
    out.sort(key=lambda item: item.departure_at, reverse=True)
    return out


@router.patch("/trips/{trip_id}", response_model=AdminTripOut)
async def admin_update_trip(
    trip_id: str,
    payload: AdminTripUpdate,
    _admin_user: dict[str, Any] = Depends(require_admin),
    store: StoreProtocol = Depends(get_store),
) -> AdminTripOut:
    """Update ride details (route, fare, seats, status) as administrator."""
    trip = await store.get_doc("trips", trip_id)
    if trip is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trip not found")

    updates: dict[str, Any] = {}
    if payload.origin_name is not None:
        updates["origin_name"] = payload.origin_name.strip()
    if payload.destination_name is not None:
        updates["destination_name"] = payload.destination_name.strip()
    if payload.fare_inr is not None:
        updates["fare_inr"] = str(payload.fare_inr)
    if payload.total_seats is not None:
        updates["total_seats"] = payload.total_seats
    if payload.available_seats is not None:
        updates["available_seats"] = payload.available_seats
    if payload.status is not None:
        updates["status"] = payload.status

    updated = await store.update_doc("trips", trip_id, updates) if updates else trip
    drv = await store.get_doc("users", updated["driver_id"])
    reqs = await store.query_eq("ride_requests", "trip_id", trip_id)
    return AdminTripOut(
        id=updated["id"],
        driver_id=updated["driver_id"],
        driver_name=drv["full_name"] if drv else "Unknown Driver",
        driver_email=drv.get("email") if drv else None,
        driver_verified=bool(drv and drv.get("driver_verification_status") == "verified"),
        origin_name=updated["origin_name"],
        destination_name=updated["destination_name"],
        departure_at=parse_dt(updated["departure_at"]),
        vehicle_type=updated.get("vehicle_type", "car"),
        total_seats=int(updated.get("total_seats", 1)),
        available_seats=int(updated.get("available_seats", 0)),
        fare_inr=Decimal(str(updated.get("fare_inr", "50.00"))),
        has_ac=bool(updated.get("has_ac", True)),
        status=updated.get("status", "upcoming"),
        bookings_count=len(reqs),
        created_at=parse_dt(updated.get("created_at") or updated["departure_at"]),
    )


@router.delete("/trips/{trip_id}", status_code=status.HTTP_204_NO_CONTENT)
async def admin_delete_trip(
    trip_id: str,
    _admin_user: dict[str, Any] = Depends(require_admin),
    store: StoreProtocol = Depends(get_store),
) -> None:
    """Delete a ride and cancel any associated pending requests."""
    trip = await store.get_doc("trips", trip_id)
    if trip is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trip not found")
    reqs = await store.query_eq("ride_requests", "trip_id", trip_id)
    for req in reqs:
        if req.get("status") in {"requested", "confirmed"}:
            await store.update_doc("ride_requests", req["id"], {"status": "cancelled"})
    await store.delete_doc("trips", trip_id)


@router.get("/bookings", response_model=list[AdminBookingOut])
async def admin_list_bookings(
    status_filter: str = Query(
        "all", pattern="^(all|requested|confirmed|declined|cancelled|completed)$"
    ),
    q: str = Query("", max_length=120),
    _admin_user: dict[str, Any] = Depends(require_admin),
    store: StoreProtocol = Depends(get_store),
) -> list[AdminBookingOut]:
    """List all ride bookings across the platform for admin monitoring."""
    reqs = await store.list_all("ride_requests")
    users_by_id = {u["id"]: u for u in await store.list_all("users")}
    trips_by_id = {t["id"]: t for t in await store.list_all("trips")}

    if status_filter != "all":
        reqs = [r for r in reqs if r.get("status") == status_filter]

    query = q.strip().lower()
    out: list[AdminBookingOut] = []
    for r in reqs:
        pax = users_by_id.get(r.get("passenger_id", ""))
        trip = trips_by_id.get(r.get("trip_id", ""))
        drv = users_by_id.get(trip["driver_id"], None) if trip else None
        pax_name = pax["full_name"] if pax else "Student"
        drv_name = drv["full_name"] if drv else "Unknown Driver"
        origin_name = trip["origin_name"] if trip else r.get("pickup_name", "")
        dest_name = trip["destination_name"] if trip else r.get("dropoff_name", "")
        if query and not (
            query in pax_name.lower()
            or query in drv_name.lower()
            or query in origin_name.lower()
            or query in dest_name.lower()
        ):
            continue
        fare_val = Decimal(str(r.get("fare_inr", trip.get("fare_inr", "50.00") if trip else "50.00")))
        seats_req = int(r.get("seats_requested", 1))
        total_val = Decimal(str(r.get("total_fare_inr", str(fare_val * seats_req))))
        out.append(
            AdminBookingOut(
                id=r["id"],
                trip_id=r["trip_id"],
                passenger_id=r["passenger_id"],
                passenger_name=pax_name,
                passenger_email=pax.get("email") if pax else None,
                driver_id=trip["driver_id"] if trip else "",
                driver_name=drv_name,
                origin_name=origin_name,
                destination_name=dest_name,
                pickup_name=r.get("pickup_name", origin_name),
                dropoff_name=r.get("dropoff_name", dest_name),
                seats_requested=seats_req,
                fare_inr=fare_val,
                total_fare_inr=total_val,
                status=r.get("status", "requested"),
                trip_status=trip.get("status", "unknown") if trip else "deleted",
                created_at=parse_dt(r["created_at"]),
            )
        )
    out.sort(key=lambda item: item.created_at, reverse=True)
    return out


@router.get("/wallets", response_model=AdminWalletOverviewOut)
async def admin_list_wallets(
    _admin_user: dict[str, Any] = Depends(require_admin),
    store: StoreProtocol = Depends(get_store),
) -> AdminWalletOverviewOut:
    """List all driver security wallets, passenger dues, and convenience fee ledger transactions."""
    return await admin_wallet_overview(store)


@router.post("/wallets/{user_id}/adjust", response_model=AdminWalletUserOut)
async def admin_adjust_wallet(
    user_id: str,
    payload: AdminWalletAdjustRequest,
    _admin_user: dict[str, Any] = Depends(require_admin),
    store: StoreProtocol = Depends(get_store),
) -> AdminWalletUserOut:
    """Credit or adjust a user's virtual wallet with full audit logging."""
    return await admin_adjust_user_wallet(store, user_id, payload)


@router.patch("/bookings/{request_id}", response_model=dict[str, str])
async def admin_update_booking_status(
    request_id: str,
    payload: AdminBookingUpdate,
    _admin_user: dict[str, Any] = Depends(require_admin),
    store: StoreProtocol = Depends(get_store),
) -> dict[str, str]:
    """Update a ride booking status from the Admin Dashboard."""
    req = await store.get_doc("ride_requests", request_id)
    if req is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Booking not found")
    updated = await store.update_doc("ride_requests", request_id, {"status": payload.status})
    return {"id": updated["id"], "status": updated["status"]}


@router.get("/feedback", response_model=list[AdminFeedbackItemOut])
async def admin_list_all_feedback(
    only_negative: bool = Query(False),
    _admin_user: dict[str, Any] = Depends(require_admin),
    store: StoreProtocol = Depends(get_store),
) -> list[AdminFeedbackItemOut]:
    """List all passenger feedback, ratings, and complaints across the platform."""
    feedbacks = await store.list_all("feedback")
    users_by_id = {u["id"]: u for u in await store.list_all("users")}

    if only_negative:
        feedbacks = [f for f in feedbacks if f.get("is_negative_report")]

    out: list[AdminFeedbackItemOut] = []
    for f in feedbacks:
        drv = users_by_id.get(f.get("driver_id", ""))
        pax = users_by_id.get(f.get("passenger_id", ""))
        out.append(
            AdminFeedbackItemOut(
                id=f["id"],
                trip_id=f["trip_id"],
                driver_id=f["driver_id"],
                driver_name=drv["full_name"] if drv else "Unknown Driver",
                driver_negative_reports=int(drv.get("negative_report_count", 0)) if drv else 0,
                driver_is_suspended=bool(drv.get("is_suspended", False)) if drv else False,
                driver_is_banned=bool(drv.get("is_banned", False)) if drv else False,
                passenger_id=f["passenger_id"],
                passenger_name=pax["full_name"] if pax else "Student",
                passenger_initials=pax["initials"] if pax else "ST",
                rating=int(f.get("rating", 5)),
                comment=f.get("comment", ""),
                is_negative_report=bool(f.get("is_negative_report", False)),
                report_reason=f.get("report_reason"),
                created_at=parse_dt(f["created_at"]),
            )
        )
    out.sort(key=lambda item: item.created_at, reverse=True)
    return out


@router.get("/wallets", response_model=AdminWalletOverviewOut)
async def admin_list_wallets(
    _admin_user: dict[str, Any] = Depends(require_admin),
    store: StoreProtocol = Depends(get_store),
) -> AdminWalletOverviewOut:
    """List all driver security wallets, passenger dues, and convenience fee ledger transactions."""
    return await admin_wallet_overview(store)


@router.post("/wallets/{user_id}/adjust", response_model=AdminWalletUserOut)
async def admin_adjust_wallet(
    user_id: str,
    payload: AdminWalletAdjustRequest,
    _admin_user: dict[str, Any] = Depends(require_admin),
    store: StoreProtocol = Depends(get_store),
) -> AdminWalletUserOut:
    """Credit or adjust a user's virtual wallet with full audit logging."""
    return await admin_adjust_user_wallet(store, user_id, payload)
