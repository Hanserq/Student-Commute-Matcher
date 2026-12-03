"""Tests for route matching, trip publishing, seat locking, rebalancing, and impact."""

from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient

ADITYA_HEADERS = {"Authorization": "Bearer dev:google:aditya.sharma@rbu.ac.in"}
DRIVER_HEADERS = {"Authorization": "Bearer dev:google:driver.new@rbu.ac.in"}
RIDER_HEADERS = {"Authorization": "Bearer dev:phone:+919112233445"}


@pytest.mark.asyncio
async def test_search_matches_returns_ranked_trips(client: AsyncClient) -> None:
    resp = await client.get(
        "/api/v1/matches/search",
        params={"origin": "Palampur", "destination": "RBU Campus", "max_detour_km": 5.0},
        headers=ADITYA_HEADERS,
    )
    assert resp.status_code == 200
    matches = resp.json()
    assert len(matches) >= 3
    scores = [m["match_score"] for m in matches]
    assert scores == sorted(scores, reverse=True)
    assert matches[0]["time_diff_minutes"] <= 30


@pytest.mark.asyncio
async def test_publish_request_accept_and_rebalance_flow(client: AsyncClient) -> None:
    departure = (datetime.now(UTC) + timedelta(hours=3)).isoformat()

    # Verify the new driver via admin before offering a ride
    drv_session = await client.post("/api/v1/auth/session", headers=DRIVER_HEADERS, json={})
    assert drv_session.status_code == 200
    driver_id = drv_session.json()["id"]
    verify_resp = await client.post(
        f"/api/v1/admin/users/{driver_id}/verify-driver",
        headers=ADITYA_HEADERS,
        json={"decision": "verified"},
    )
    assert verify_resp.status_code == 200
    verify_stu = await client.post(
        f"/api/v1/admin/users/{driver_id}/verify-student",
        headers=ADITYA_HEADERS,
        json={"decision": "verified"},
    )
    assert verify_stu.status_code == 200

    # Driver funds Security Wallet with minimum >= Rs 200
    topup_resp = await client.post(
        "/api/v1/wallet/topup",
        headers=DRIVER_HEADERS,
        json={"amount_inr": 300, "payment_method": "upi"},
    )
    assert topup_resp.status_code == 200
    assert topup_resp.json()["is_security_met"] is True

    # 1. Verified driver publishes a 1-seat trip
    trip_resp = await client.post(
        "/api/v1/trips",
        headers=DRIVER_HEADERS,
        json={
            "origin_name": "Palampur",
            "origin_landmark": "Neugal Café",
            "destination_name": "RBU Campus",
            "destination_gate": "Main Gate",
            "departure_at": departure,
            "vehicle_type": "car",
            "total_seats": 1,
            "max_detour_km": 2.0,
            "pickup_flexibility_min": 15,
            "has_ac": True,
        },
    )
    assert trip_resp.status_code == 201
    assert trip_resp.json()["created_at"] is not None
    trip_id = trip_resp.json()["id"]

    # Search matches includes created_at published timestamp
    match_resp = await client.get(
        "/api/v1/matches/search",
        params={
            "origin": "Palampur",
            "destination": "RBU Campus",
            "departure_at": departure,
            "max_detour_km": 5.0,
        },
        headers=RIDER_HEADERS,
    )
    assert match_resp.status_code == 200
    assert any(m["trip_id"] == trip_id and m["created_at"] is not None for m in match_resp.json())

    # 2. Rider requests seat
    req_resp = await client.post(
        "/api/v1/ride-requests",
        headers=RIDER_HEADERS,
        json={"trip_id": trip_id, "pickup_name": "Palampur", "dropoff_name": "RBU Campus"},
    )
    assert req_resp.status_code == 201
    req_id = req_resp.json()["id"]

    # 3. Driver accepts seat request (available_seats drops to 0)
    acc_resp = await client.post(f"/api/v1/ride-requests/{req_id}/accept", headers=DRIVER_HEADERS)
    assert acc_resp.status_code == 200
    assert acc_resp.json()["status"] == "confirmed"

    # Driver's My Trips shows upcoming trip with created_at
    my_before = await client.get("/api/v1/trips/my", headers=DRIVER_HEADERS)
    assert my_before.status_code == 200
    assert any(t["id"] == trip_id and t["created_at"] is not None for t in my_before.json()["upcoming"])

    # 4. Another rider cannot request a seat on the now-full upcoming trip
    full_resp = await client.post(
        "/api/v1/ride-requests",
        headers=ADITYA_HEADERS,
        json={"trip_id": trip_id, "pickup_name": "Palampur", "dropoff_name": "RBU Campus"},
    )
    assert full_resp.status_code == 409

    # Driver starts trip -> moves from upcoming to active in My Trips
    start_resp = await client.post(f"/api/v1/trips/{trip_id}/start", headers=DRIVER_HEADERS)
    assert start_resp.status_code == 200
    my_active = await client.get("/api/v1/trips/my", headers=DRIVER_HEADERS)
    assert any(t["id"] == trip_id for t in my_active.json()["active"])

    # 5. Driver cancels trip -> triggers rebalance event and moves to cancelled in My Trips
    cancel_resp = await client.post(f"/api/v1/trips/{trip_id}/cancel", headers=DRIVER_HEADERS)
    assert cancel_resp.status_code == 200
    events = cancel_resp.json()
    assert len(events) == 1
    assert events[0]["status"] == "pending"

    my_cancelled = await client.get("/api/v1/trips/my", headers=DRIVER_HEADERS)
    assert any(t["id"] == trip_id for t in my_cancelled.json()["cancelled"])


@pytest.mark.asyncio
async def test_rebalance_accept_and_impact_endpoints(client: AsyncClient) -> None:
    events_resp = await client.get("/api/v1/rebalance/events", headers=ADITYA_HEADERS)
    assert events_resp.status_code == 200
    events = events_resp.json()
    assert len(events) >= 1
    pending = events[0]
    alt_trip_id = pending["candidates"][0]["trip_id"]

    accept_resp = await client.post(
        f"/api/v1/rebalance/events/{pending['id']}/accept",
        headers=ADITYA_HEADERS,
        json={"selected_trip_id": alt_trip_id},
    )
    assert accept_resp.status_code == 200
    assert accept_resp.json()["status"] == "reassigned"

    impact_resp = await client.get("/api/v1/impact/summary", headers=ADITYA_HEADERS)
    assert impact_resp.status_code == 200
    impact = impact_resp.json()
    assert float(impact["total_saved_inr"]) > 0
    assert len(impact["weekly_series"]) == 8

    community_resp = await client.get("/api/v1/impact/community", headers=ADITYA_HEADERS)
    assert community_resp.status_code == 200
    assert community_resp.json()["campus_name"] == "RBU Campus"

    incoming_resp = await client.get("/api/v1/ride-requests/incoming", headers=ADITYA_HEADERS)
    assert incoming_resp.status_code == 200
    incoming = incoming_resp.json()
    assert len(incoming["offered_rides"]) >= 1
    assert len(incoming["requests"]) >= 1


@pytest.mark.asyncio
async def test_complete_booking_acceptance_and_my_trips_workflow(client: AsyncClient) -> None:
    user_a_headers = {"Authorization": "Bearer dev:google:driver.e2e@rbu.ac.in"}
    user_b_headers = {"Authorization": "Bearer dev:google:passenger.e2e@rbu.ac.in"}

    # Provision User A (driver) & User B (passenger) with full contact details & vehicle
    ua_session = await client.post("/api/v1/auth/session", headers=user_a_headers, json={"full_name": "Rohan Verma"})
    assert ua_session.status_code == 200
    user_a_id = ua_session.json()["id"]

    ub_session = await client.post("/api/v1/auth/session", headers=user_b_headers, json={"full_name": "Priya Nair"})
    assert ub_session.status_code == 200

    await client.patch(
        "/api/v1/users/me",
        headers=user_a_headers,
        json={"phone": "+919816000111", "email": "driver.e2e@rbu.ac.in"},
    )
    await client.patch(
        "/api/v1/users/me",
        headers=user_b_headers,
        json={"phone": "+919816000222", "email": "passenger.e2e@rbu.ac.in"},
    )

    # Add vehicle for User A, verify User A as student & driver, and fund wallet
    veh_resp = await client.post(
        "/api/v1/users/me/vehicles",
        headers=user_a_headers,
        json={
            "vehicle_type": "car",
            "label": "Maruti Swift Dzire",
            "registration_number": "HP37D1234",
            "total_passenger_capacity": 3,
            "has_ac": True,
            "is_default": True,
        },
    )
    assert veh_resp.status_code == 201
    await client.post(
        f"/api/v1/admin/users/{user_a_id}/verify-student",
        headers=ADITYA_HEADERS,
        json={"decision": "verified"},
    )
    await client.post(
        f"/api/v1/admin/users/{user_a_id}/verify-driver",
        headers=ADITYA_HEADERS,
        json={"decision": "verified"},
    )
    await client.post(
        "/api/v1/wallet/topup",
        headers=user_a_headers,
        json={"amount_inr": 300, "payment_method": "upi"},
    )

    # 1. User A offers a ride (even at a non-08:00 departure time tomorrow)
    departure = (datetime.now(UTC) + timedelta(days=1, hours=6)).isoformat()
    trip_resp = await client.post(
        "/api/v1/trips",
        headers=user_a_headers,
        json={
            "origin_name": "Palampur",
            "origin_landmark": "Neugal Café",
            "destination_name": "RBU Campus",
            "destination_gate": "Main Gate",
            "departure_at": departure,
            "vehicle_type": "car",
            "total_seats": 3,
            "max_detour_km": 3.0,
            "pickup_flexibility_min": 15,
            "has_ac": True,
        },
    )
    assert trip_resp.status_code == 201
    trip_id = trip_resp.json()["id"]

    # 2. User B searches for available rides without manual refresh / exact time match
    search_resp = await client.get(
        "/api/v1/matches/search",
        params={"origin": "Palampur", "destination": "RBU Campus", "max_detour_km": 5.0},
        headers=user_b_headers,
    )
    assert search_resp.status_code == 200
    assert search_resp.headers.get("cache-control") == "no-store"
    matches = search_resp.json()
    matched_trip = next((m for m in matches if m["trip_id"] == trip_id), None)
    assert matched_trip is not None
    assert matched_trip["driver"]["full_name"] == "Rohan Verma"
    assert matched_trip["driver"]["phone"] == "+919816000111"
    assert matched_trip["driver"]["vehicle_label"] == "Maruti Swift Dzire"

    # 3. User B books User A's ride
    book_resp = await client.post(
        "/api/v1/ride-requests",
        headers=user_b_headers,
        json={
            "trip_id": trip_id,
            "pickup_name": "Palampur",
            "dropoff_name": "RBU Campus",
            "seats_requested": 1,
        },
    )
    assert book_resp.status_code == 201
    req_id = book_resp.json()["id"]

    # 4. User A receives the booking request with User B's contact details
    inc_resp = await client.get("/api/v1/ride-requests/incoming", headers=user_a_headers)
    assert inc_resp.status_code == 200
    assert inc_resp.headers.get("cache-control") == "no-store"
    inc_req = next((r for r in inc_resp.json()["requests"] if r["id"] == req_id), None)
    assert inc_req is not None
    assert inc_req["status"] == "requested"
    assert inc_req["requester_name"] == "Priya Nair"
    assert inc_req["requester_phone"] == "+919816000222"
    assert inc_req["requester_email"] == "passenger.e2e@rbu.ac.in"

    # 5. User A accepts the request
    acc_resp = await client.post(f"/api/v1/ride-requests/{req_id}/accept", headers=user_a_headers)
    assert acc_resp.status_code == 200
    assert acc_resp.json()["status"] == "confirmed"

    # 6 & 7. Accepted trip appears in User B's My Trips with User A's contact & vehicle info
    ub_trips_resp = await client.get("/api/v1/trips/my", headers=user_b_headers)
    assert ub_trips_resp.status_code == 200
    assert ub_trips_resp.headers.get("cache-control") == "no-store"
    ub_upcoming = ub_trips_resp.json()["upcoming"]
    ub_trip = next((t for t in ub_upcoming if t["id"] == trip_id), None)
    assert ub_trip is not None
    assert ub_trip["role"] == "passenger"
    assert ub_trip["request_status"] == "confirmed"
    assert ub_trip["driver"]["full_name"] == "Rohan Verma"
    assert ub_trip["driver"]["phone"] == "+919816000111"
    assert ub_trip["driver"]["email"] == "driver.e2e@rbu.ac.in"
    assert ub_trip["driver"]["is_verified"] is True
    assert ub_trip["driver"]["vehicle_label"] == "Maruti Swift Dzire"
    assert ub_trip["driver"]["vehicle_registration"] == "HP37D1234"

    # 8. User A can view User B's contact details & booking status in My Trips
    ua_trips_resp = await client.get("/api/v1/trips/my", headers=user_a_headers)
    assert ua_trips_resp.status_code == 200
    ua_trip = next((t for t in ua_trips_resp.json()["upcoming"] if t["id"] == trip_id), None)
    assert ua_trip is not None
    assert len(ua_trip["passengers"]) == 1
    assert ua_trip["passengers"][0]["full_name"] == "Priya Nair"
    assert ua_trip["passengers"][0]["phone"] == "+919816000222"
    assert ua_trip["passengers"][0]["email"] == "passenger.e2e@rbu.ac.in"
    assert ua_trip["passengers"][0]["status"] == "confirmed"

    # 9. Complete the trip -> both users see completed status
    comp_resp = await client.post(f"/api/v1/trips/{trip_id}/complete", headers=user_a_headers)
    assert comp_resp.status_code == 200
    assert comp_resp.json()["status"] == "completed"

    ub_after_comp = await client.get("/api/v1/trips/my", headers=user_b_headers)
    assert any(t["id"] == trip_id and t["status"] == "completed" for t in ub_after_comp.json()["completed"])
    ua_after_comp = await client.get("/api/v1/trips/my", headers=user_a_headers)
    assert any(t["id"] == trip_id and t["status"] == "completed" for t in ua_after_comp.json()["completed"])


@pytest.mark.asyncio
async def test_intercity_chandigarh_to_palampur_area_and_show_all_search(client: AsyncClient) -> None:
    drv_headers = {"Authorization": "Bearer dev:google:chd.driver@rbu.ac.in"}
    pax_headers = {"Authorization": "Bearer dev:google:chd.passenger@rbu.ac.in"}

    drv = await client.post("/api/v1/auth/session", headers=drv_headers, json={"full_name": "Karan Gill"})
    assert drv.status_code == 200
    drv_id = drv.json()["id"]
    await client.post("/api/v1/auth/session", headers=pax_headers, json={"full_name": "Meera Joshi"})

    await client.post(
        f"/api/v1/admin/users/{drv_id}/verify-student",
        headers=ADITYA_HEADERS,
        json={"decision": "verified"},
    )
    await client.post(
        f"/api/v1/admin/users/{drv_id}/verify-driver",
        headers=ADITYA_HEADERS,
        json={"decision": "verified"},
    )
    await client.post(
        "/api/v1/wallet/topup",
        headers=drv_headers,
        json={"amount_inr": 300, "payment_method": "upi"},
    )

    departure = (datetime.now(UTC) + timedelta(days=1, hours=2)).isoformat()
    trip_resp = await client.post(
        "/api/v1/trips",
        headers=drv_headers,
        json={
            "origin_name": "Chandigarh",
            "origin_landmark": "Sector 17",
            "origin_lat": 30.7333,
            "origin_lng": 76.7794,
            "destination_name": "Palampur",
            "destination_gate": "Main Stand",
            "dest_lat": 32.1109,
            "dest_lng": 76.5363,
            "departure_at": departure,
            "vehicle_type": "car",
            "total_seats": 3,
            "max_detour_km": 2.0,
            "pickup_flexibility_min": 15,
            "has_ac": True,
        },
    )
    assert trip_resp.status_code == 201
    trip_id = trip_resp.json()["id"]

    # Passenger searching from Mohali (near Chandigarh) to Palampur finds the ride
    area_search = await client.get(
        "/api/v1/matches/search",
        params={
            "origin": "Mohali",
            "destination": "Palampur",
            "origin_lat": 30.7046,
            "origin_lng": 76.7179,
            "dest_lat": 32.1109,
            "dest_lng": 76.5363,
            "max_detour_km": 5.0,
        },
        headers=pax_headers,
    )
    assert area_search.status_code == 200
    assert any(m["trip_id"] == trip_id for m in area_search.json())

    # Passenger browsing with show_all=true also sees the Chandigarh -> Palampur ride
    browse_all = await client.get(
        "/api/v1/matches/search",
        params={"origin": "Palampur", "destination": "RBU Campus", "show_all": True},
        headers=pax_headers,
    )
    assert browse_all.status_code == 200
    assert any(m["trip_id"] == trip_id for m in browse_all.json())
