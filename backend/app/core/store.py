"""Cloud Firestore persistence store and in-memory test double."""

from __future__ import annotations

import asyncio
import copy
from datetime import UTC, datetime
from typing import Any, Protocol

from fastapi import HTTPException, status
from firebase_admin import firestore
from google.cloud.firestore_v1.base_query import FieldFilter

from app.core.constants import EPHEMERAL_TTL_DELTA
from app.core.firebase import get_firestore_client


def utc_now_iso() -> str:
    """Return ISO-8601 UTC timestamp string."""
    return datetime.now(UTC).isoformat()


def ttl_expires_at() -> datetime:
    """Return UTC datetime for Firestore TTL auto-expiry of ephemeral documents."""
    return datetime.now(UTC) + EPHEMERAL_TTL_DELTA


def parse_dt(value: datetime | str) -> datetime:
    """Normalize Firestore Timestamp/datetime or ISO string to UTC-aware datetime."""
    if isinstance(value, datetime):
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)
    dt = datetime.fromisoformat(value)
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


class StoreProtocol(Protocol):
    """Async repository interface backed by Cloud Firestore or MemoryStore."""

    async def ping(self) -> None: ...
    async def get_doc(self, collection: str, doc_id: str) -> dict[str, Any] | None: ...
    async def set_doc(self, collection: str, doc_id: str, data: dict[str, Any]) -> dict[str, Any]: ...
    async def update_doc(self, collection: str, doc_id: str, fields: dict[str, Any]) -> dict[str, Any]: ...
    async def delete_doc(self, collection: str, doc_id: str) -> None: ...
    async def adjust_wallet_tx(
        self,
        *,
        user_id: str,
        delta_balance_inr: float = 0.0,
        delta_pending_dues_inr: float = 0.0,
        tx_doc: dict[str, Any],
        require_non_negative: bool = False,
    ) -> dict[str, Any]: ...
    async def query_eq(self, collection: str, field: str, value: Any) -> list[dict[str, Any]]: ...
    async def query_where(
        self,
        collection: str,
        *,
        filters: list[tuple[str, str, Any]] | None = None,
        order_by: str | None = None,
        descending: bool = False,
        limit: int | None = None,
    ) -> list[dict[str, Any]]: ...
    async def get_docs_batch(
        self, collection: str, doc_ids: list[str]
    ) -> dict[str, dict[str, Any]]: ...
    async def increment_doc(
        self,
        collection: str,
        doc_id: str,
        increments: dict[str, int | float],
        *,
        defaults: dict[str, Any] | None = None,
    ) -> None: ...
    async def commit_batch(self, operations: list[dict[str, Any]]) -> None: ...
    async def list_all(self, collection: str) -> list[dict[str, Any]]: ...
    async def create_ride_request_tx(
        self,
        *,
        trip_id: str,
        passenger_id: str,
        request_doc: dict[str, Any],
    ) -> dict[str, Any]: ...
    async def accept_ride_request_tx(
        self,
        *,
        request_id: str,
        driver_id: str,
    ) -> dict[str, Any]: ...
    async def decline_ride_request_tx(
        self,
        *,
        request_id: str,
        driver_id: str,
    ) -> dict[str, Any]: ...
    async def reopen_ride_request_tx(
        self,
        *,
        request_id: str,
        driver_id: str,
    ) -> dict[str, Any]: ...
    async def cancel_ride_request_tx(
        self,
        *,
        request_id: str,
        passenger_id: str,
    ) -> dict[str, Any]: ...
    async def accept_rebalance_tx(
        self,
        *,
        event_id: str,
        passenger_id: str,
        selected_trip_id: str,
    ) -> dict[str, Any]: ...


class FirestoreStore:
    """Async wrapper over Google Cloud Firestore Admin SDK."""

    def __init__(self) -> None:
        self._client = get_firestore_client()

    async def ping(self) -> None:
        await asyncio.to_thread(lambda: list(self._client.collection("users").limit(1).stream()))

    async def get_doc(self, collection: str, doc_id: str) -> dict[str, Any] | None:
        def _run() -> dict[str, Any] | None:
            snap = self._client.collection(collection).document(doc_id).get()
            if not snap.exists:
                return None
            data = snap.to_dict() or {}
            data.setdefault("id", snap.id)
            return data

        return await asyncio.to_thread(_run)

    async def delete_doc(self, collection: str, doc_id: str) -> None:
        await asyncio.to_thread(
            lambda: self._client.collection(collection).document(doc_id).delete()
        )

    async def adjust_wallet_tx(
        self,
        *,
        user_id: str,
        delta_balance_inr: float = 0.0,
        delta_pending_dues_inr: float = 0.0,
        tx_doc: dict[str, Any],
        require_non_negative: bool = False,
    ) -> dict[str, Any]:
        from decimal import Decimal, ROUND_HALF_UP

        def _q(val: Decimal) -> Decimal:
            return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

        def _run() -> dict[str, Any]:
            tx = self._client.transaction()
            user_ref = self._client.collection("users").document(user_id)
            ledger_ref = self._client.collection("wallet_transactions").document(tx_doc["id"])

            @firestore.transactional
            def _in_tx(transaction):
                snap = user_ref.get(transaction=transaction)
                if not snap.exists:
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail="User account not found",
                    )
                user_data = snap.to_dict() or {}
                cur_bal = Decimal(str(user_data.get("wallet_balance_inr", "0.00")))
                cur_dues = Decimal(str(user_data.get("pending_dues_inr", "0.00")))
                new_bal = _q(cur_bal + Decimal(str(delta_balance_inr)))
                new_dues = max(Decimal("0.00"), _q(cur_dues + Decimal(str(delta_pending_dues_inr))))
                if require_non_negative and new_bal < Decimal("0.00"):
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Insufficient wallet balance for this debit",
                    )
                transaction.update(
                    user_ref,
                    {
                        "wallet_balance_inr": str(new_bal),
                        "pending_dues_inr": str(new_dues),
                    },
                )
                ledger_payload = {
                    **tx_doc,
                    "balance_after_inr": str(new_bal),
                }
                transaction.set(ledger_ref, ledger_payload)
                return {**user_data, "wallet_balance_inr": str(new_bal), "pending_dues_inr": str(new_dues), "id": snap.id}

            return _in_tx(tx)

        return await asyncio.to_thread(_run)

    async def set_doc(self, collection: str, doc_id: str, data: dict[str, Any]) -> dict[str, Any]:
        payload = {**data, "id": doc_id}
        await asyncio.to_thread(
            lambda: self._client.collection(collection).document(doc_id).set(payload)
        )
        return payload

    async def update_doc(self, collection: str, doc_id: str, fields: dict[str, Any]) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            ref = self._client.collection(collection).document(doc_id)
            ref.update(fields)
            snap = ref.get()
            data = snap.to_dict() or {}
            data.setdefault("id", snap.id)
            return data

        return await asyncio.to_thread(_run)

    async def delete_doc(self, collection: str, doc_id: str) -> None:
        await asyncio.to_thread(
            lambda: self._client.collection(collection).document(doc_id).delete()
        )

    async def adjust_wallet_tx(
        self,
        *,
        user_id: str,
        delta_balance_inr: float = 0.0,
        delta_pending_dues_inr: float = 0.0,
        tx_doc: dict[str, Any],
        require_non_negative: bool = False,
    ) -> dict[str, Any]:
        from decimal import Decimal, ROUND_HALF_UP

        def _q(val: Decimal) -> Decimal:
            return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

        def _run() -> dict[str, Any]:
            tx = self._client.transaction()
            user_ref = self._client.collection("users").document(user_id)
            ledger_ref = self._client.collection("wallet_transactions").document(tx_doc["id"])

            @firestore.transactional
            def _in_tx(transaction):
                snap = user_ref.get(transaction=transaction)
                if not snap.exists:
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail="User account not found",
                    )
                user_data = snap.to_dict() or {}
                cur_bal = Decimal(str(user_data.get("wallet_balance_inr", "0.00")))
                cur_dues = Decimal(str(user_data.get("pending_dues_inr", "0.00")))
                new_bal = _q(cur_bal + Decimal(str(delta_balance_inr)))
                new_dues = max(Decimal("0.00"), _q(cur_dues + Decimal(str(delta_pending_dues_inr))))
                if require_non_negative and new_bal < Decimal("0.00"):
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Insufficient wallet balance for this debit",
                    )
                transaction.update(
                    user_ref,
                    {
                        "wallet_balance_inr": str(new_bal),
                        "pending_dues_inr": str(new_dues),
                    },
                )
                ledger_payload = {
                    **tx_doc,
                    "balance_after_inr": str(new_bal),
                }
                transaction.set(ledger_ref, ledger_payload)
                return {**user_data, "wallet_balance_inr": str(new_bal), "pending_dues_inr": str(new_dues), "id": snap.id}

            return _in_tx(tx)

        return await asyncio.to_thread(_run)

    async def query_eq(self, collection: str, field: str, value: Any) -> list[dict[str, Any]]:
        return await self.query_where(collection, filters=[(field, "==", value)])

    async def query_where(
        self,
        collection: str,
        *,
        filters: list[tuple[str, str, Any]] | None = None,
        order_by: str | None = None,
        descending: bool = False,
        limit: int | None = None,
    ) -> list[dict[str, Any]]:
        def _run() -> list[dict[str, Any]]:
            base_q: Any = self._client.collection(collection)
            for field, op, value in filters or []:
                base_q = base_q.where(filter=FieldFilter(field, op, value))

            q: Any = base_q
            if order_by:
                direction = (
                    firestore.Query.DESCENDING if descending else firestore.Query.ASCENDING
                )
                q = q.order_by(order_by, direction=direction)
            if limit is not None:
                q = q.limit(limit)

            try:
                items = []
                for snap in q.stream():
                    data = snap.to_dict() or {}
                    data.setdefault("id", snap.id)
                    items.append(data)
                return items
            except Exception as exc:
                # Fallback when a composite index is not yet deployed in Firestore
                if not order_by:
                    raise exc
                items = []
                for snap in base_q.stream():
                    data = snap.to_dict() or {}
                    data.setdefault("id", snap.id)
                    items.append(data)
                items.sort(key=lambda d: str(d.get(order_by) or ""), reverse=descending)
                if limit is not None:
                    items = items[:limit]
                return items

        return await asyncio.to_thread(_run)

    async def get_docs_batch(
        self, collection: str, doc_ids: list[str]
    ) -> dict[str, dict[str, Any]]:
        unique_ids = [doc_id for doc_id in dict.fromkeys(doc_ids) if doc_id]
        if not unique_ids:
            return {}

        def _run() -> dict[str, dict[str, Any]]:
            col = self._client.collection(collection)
            refs = [col.document(doc_id) for doc_id in unique_ids]
            result: dict[str, dict[str, Any]] = {}
            for snap in self._client.get_all(refs):
                if snap.exists:
                    data = snap.to_dict() or {}
                    data.setdefault("id", snap.id)
                    result[snap.id] = data
            return result

        return await asyncio.to_thread(_run)

    async def increment_doc(
        self,
        collection: str,
        doc_id: str,
        increments: dict[str, int | float],
        *,
        defaults: dict[str, Any] | None = None,
    ) -> None:
        def _run() -> None:
            ref = self._client.collection(collection).document(doc_id)
            payload: dict[str, Any] = {**(defaults or {}), "id": doc_id}
            for k, v in increments.items():
                payload[k] = firestore.Increment(v)
            ref.set(payload, merge=True)

        await asyncio.to_thread(_run)

    async def commit_batch(self, operations: list[dict[str, Any]]) -> None:
        if not operations:
            return

        def _run() -> None:
            batch = self._client.batch()
            for op in operations:
                kind = op["op"]
                ref = self._client.collection(op["collection"]).document(op["doc_id"])
                if kind == "set":
                    payload = {**op["data"], "id": op["doc_id"]}
                    batch.set(ref, payload)
                elif kind == "update":
                    batch.update(ref, op["fields"])
                elif kind == "increment":
                    payload = {**(op.get("defaults") or {}), "id": op["doc_id"]}
                    for k, v in op["increments"].items():
                        payload[k] = firestore.Increment(v)
                    batch.set(ref, payload, merge=True)
            batch.commit()

        await asyncio.to_thread(_run)

    async def delete_doc(self, collection: str, doc_id: str) -> None:
        await asyncio.to_thread(
            lambda: self._client.collection(collection).document(doc_id).delete()
        )

    async def adjust_wallet_tx(
        self,
        *,
        user_id: str,
        delta_balance_inr: float = 0.0,
        delta_pending_dues_inr: float = 0.0,
        tx_doc: dict[str, Any],
        require_non_negative: bool = False,
    ) -> dict[str, Any]:
        from decimal import Decimal, ROUND_HALF_UP

        def _q(val: Decimal) -> Decimal:
            return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

        def _run() -> dict[str, Any]:
            tx = self._client.transaction()
            user_ref = self._client.collection("users").document(user_id)
            ledger_ref = self._client.collection("wallet_transactions").document(tx_doc["id"])

            @firestore.transactional
            def _in_tx(transaction):
                snap = user_ref.get(transaction=transaction)
                if not snap.exists:
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail="User account not found",
                    )
                user_data = snap.to_dict() or {}
                cur_bal = Decimal(str(user_data.get("wallet_balance_inr", "0.00")))
                cur_dues = Decimal(str(user_data.get("pending_dues_inr", "0.00")))
                new_bal = _q(cur_bal + Decimal(str(delta_balance_inr)))
                new_dues = max(Decimal("0.00"), _q(cur_dues + Decimal(str(delta_pending_dues_inr))))
                if require_non_negative and new_bal < Decimal("0.00"):
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Insufficient wallet balance for this debit",
                    )
                transaction.update(
                    user_ref,
                    {
                        "wallet_balance_inr": str(new_bal),
                        "pending_dues_inr": str(new_dues),
                    },
                )
                ledger_payload = {
                    **tx_doc,
                    "balance_after_inr": str(new_bal),
                }
                transaction.set(ledger_ref, ledger_payload)
                return {**user_data, "wallet_balance_inr": str(new_bal), "pending_dues_inr": str(new_dues), "id": snap.id}

            return _in_tx(tx)

        return await asyncio.to_thread(_run)

    async def list_all(self, collection: str) -> list[dict[str, Any]]:
        def _run() -> list[dict[str, Any]]:
            snaps = self._client.collection(collection).stream()
            items = []
            for snap in snaps:
                data = snap.to_dict() or {}
                data.setdefault("id", snap.id)
                items.append(data)
            return items

        return await asyncio.to_thread(_run)

    async def delete_doc(self, collection: str, doc_id: str) -> None:
        await asyncio.to_thread(
            lambda: self._client.collection(collection).document(doc_id).delete()
        )

    async def adjust_wallet_tx(
        self,
        *,
        user_id: str,
        delta_balance_inr: float = 0.0,
        delta_pending_dues_inr: float = 0.0,
        tx_doc: dict[str, Any],
        require_non_negative: bool = False,
    ) -> dict[str, Any]:
        from decimal import Decimal, ROUND_HALF_UP

        def _q(val: Decimal) -> Decimal:
            return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

        def _run() -> dict[str, Any]:
            tx = self._client.transaction()
            user_ref = self._client.collection("users").document(user_id)
            ledger_ref = self._client.collection("wallet_transactions").document(tx_doc["id"])

            @firestore.transactional
            def _in_tx(transaction):
                snap = user_ref.get(transaction=transaction)
                if not snap.exists:
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail="User account not found",
                    )
                user_data = snap.to_dict() or {}
                cur_bal = Decimal(str(user_data.get("wallet_balance_inr", "0.00")))
                cur_dues = Decimal(str(user_data.get("pending_dues_inr", "0.00")))
                new_bal = _q(cur_bal + Decimal(str(delta_balance_inr)))
                new_dues = max(Decimal("0.00"), _q(cur_dues + Decimal(str(delta_pending_dues_inr))))
                if require_non_negative and new_bal < Decimal("0.00"):
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Insufficient wallet balance for this debit",
                    )
                transaction.update(
                    user_ref,
                    {
                        "wallet_balance_inr": str(new_bal),
                        "pending_dues_inr": str(new_dues),
                    },
                )
                ledger_payload = {
                    **tx_doc,
                    "balance_after_inr": str(new_bal),
                }
                transaction.set(ledger_ref, ledger_payload)
                return {**user_data, "wallet_balance_inr": str(new_bal), "pending_dues_inr": str(new_dues), "id": snap.id}

            return _in_tx(tx)

        return await asyncio.to_thread(_run)

    async def create_ride_request_tx(
        self,
        *,
        trip_id: str,
        passenger_id: str,
        request_doc: dict[str, Any],
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            existing = list(
                self._client.collection("ride_requests")
                .where(filter=FieldFilter("trip_id", "==", trip_id))
                .stream()
            )
            for snap in existing:
                row = snap.to_dict() or {}
                if row.get("passenger_id") == passenger_id and row.get("status") in (
                    "requested",
                    "confirmed",
                ):
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail="You already have an active request for this trip",
                    )

            tx = self._client.transaction()
            trip_ref = self._client.collection("trips").document(trip_id)
            req_ref = self._client.collection("ride_requests").document(request_doc["id"])

            @firestore.transactional
            def _in_tx(transaction):
                trip_snap = trip_ref.get(transaction=transaction)
                if not trip_snap.exists:
                    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trip not found")
                trip = trip_snap.to_dict() or {}
                if trip.get("driver_id") == passenger_id:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Cannot request a seat on your own trip",
                    )
                if trip.get("status") != "upcoming":
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Trip is no longer accepting requests",
                    )
                if trip.get("is_paused"):
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail="Bookings are currently paused for this trip",
                    )
                seats_req = max(1, int(request_doc.get("seats_requested", 1)))
                if int(trip.get("available_seats", 0)) < seats_req:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail="No available seats remaining on this trip",
                    )
                payload = {
                    **request_doc,
                    "estimated_saving_inr": str(trip.get("estimated_saving_inr", "42.00")),
                }
                transaction.set(req_ref, payload)
                return payload

            return _in_tx(tx)

        return await asyncio.to_thread(_run)

    async def delete_doc(self, collection: str, doc_id: str) -> None:
        await asyncio.to_thread(
            lambda: self._client.collection(collection).document(doc_id).delete()
        )

    async def adjust_wallet_tx(
        self,
        *,
        user_id: str,
        delta_balance_inr: float = 0.0,
        delta_pending_dues_inr: float = 0.0,
        tx_doc: dict[str, Any],
        require_non_negative: bool = False,
    ) -> dict[str, Any]:
        from decimal import Decimal, ROUND_HALF_UP

        def _q(val: Decimal) -> Decimal:
            return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

        def _run() -> dict[str, Any]:
            tx = self._client.transaction()
            user_ref = self._client.collection("users").document(user_id)
            ledger_ref = self._client.collection("wallet_transactions").document(tx_doc["id"])

            @firestore.transactional
            def _in_tx(transaction):
                snap = user_ref.get(transaction=transaction)
                if not snap.exists:
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail="User account not found",
                    )
                user_data = snap.to_dict() or {}
                cur_bal = Decimal(str(user_data.get("wallet_balance_inr", "0.00")))
                cur_dues = Decimal(str(user_data.get("pending_dues_inr", "0.00")))
                new_bal = _q(cur_bal + Decimal(str(delta_balance_inr)))
                new_dues = max(Decimal("0.00"), _q(cur_dues + Decimal(str(delta_pending_dues_inr))))
                if require_non_negative and new_bal < Decimal("0.00"):
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Insufficient wallet balance for this debit",
                    )
                transaction.update(
                    user_ref,
                    {
                        "wallet_balance_inr": str(new_bal),
                        "pending_dues_inr": str(new_dues),
                    },
                )
                ledger_payload = {
                    **tx_doc,
                    "balance_after_inr": str(new_bal),
                }
                transaction.set(ledger_ref, ledger_payload)
                return {**user_data, "wallet_balance_inr": str(new_bal), "pending_dues_inr": str(new_dues), "id": snap.id}

            return _in_tx(tx)

        return await asyncio.to_thread(_run)

    async def accept_ride_request_tx(
        self,
        *,
        request_id: str,
        driver_id: str,
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            tx = self._client.transaction()
            req_ref = self._client.collection("ride_requests").document(request_id)

            @firestore.transactional
            def _in_tx(transaction):
                req_snap = req_ref.get(transaction=transaction)
                if not req_snap.exists:
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail="Ride request not found",
                    )
                req = req_snap.to_dict() or {}
                trip_ref = self._client.collection("trips").document(req["trip_id"])
                trip_snap = trip_ref.get(transaction=transaction)
                if not trip_snap.exists:
                    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trip not found")
                trip = trip_snap.to_dict() or {}
                if trip.get("driver_id") != driver_id:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Not the trip driver",
                    )
                if req.get("status") != "requested":
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Request is not pending",
                    )
                seats_req = max(1, int(req.get("seats_requested", 1)))
                seats = int(trip.get("available_seats", 0))
                if seats < seats_req:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail="Trip is already full",
                    )
                transaction.update(trip_ref, {"available_seats": seats - seats_req})
                transaction.update(req_ref, {"status": "confirmed"})
                req["status"] = "confirmed"
                req["id"] = req_snap.id
                return req

            return _in_tx(tx)

        return await asyncio.to_thread(_run)

    async def delete_doc(self, collection: str, doc_id: str) -> None:
        await asyncio.to_thread(
            lambda: self._client.collection(collection).document(doc_id).delete()
        )

    async def adjust_wallet_tx(
        self,
        *,
        user_id: str,
        delta_balance_inr: float = 0.0,
        delta_pending_dues_inr: float = 0.0,
        tx_doc: dict[str, Any],
        require_non_negative: bool = False,
    ) -> dict[str, Any]:
        from decimal import Decimal, ROUND_HALF_UP

        def _q(val: Decimal) -> Decimal:
            return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

        def _run() -> dict[str, Any]:
            tx = self._client.transaction()
            user_ref = self._client.collection("users").document(user_id)
            ledger_ref = self._client.collection("wallet_transactions").document(tx_doc["id"])

            @firestore.transactional
            def _in_tx(transaction):
                snap = user_ref.get(transaction=transaction)
                if not snap.exists:
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail="User account not found",
                    )
                user_data = snap.to_dict() or {}
                cur_bal = Decimal(str(user_data.get("wallet_balance_inr", "0.00")))
                cur_dues = Decimal(str(user_data.get("pending_dues_inr", "0.00")))
                new_bal = _q(cur_bal + Decimal(str(delta_balance_inr)))
                new_dues = max(Decimal("0.00"), _q(cur_dues + Decimal(str(delta_pending_dues_inr))))
                if require_non_negative and new_bal < Decimal("0.00"):
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Insufficient wallet balance for this debit",
                    )
                transaction.update(
                    user_ref,
                    {
                        "wallet_balance_inr": str(new_bal),
                        "pending_dues_inr": str(new_dues),
                    },
                )
                ledger_payload = {
                    **tx_doc,
                    "balance_after_inr": str(new_bal),
                }
                transaction.set(ledger_ref, ledger_payload)
                return {**user_data, "wallet_balance_inr": str(new_bal), "pending_dues_inr": str(new_dues), "id": snap.id}

            return _in_tx(tx)

        return await asyncio.to_thread(_run)

    async def decline_ride_request_tx(
        self,
        *,
        request_id: str,
        driver_id: str,
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            tx = self._client.transaction()
            req_ref = self._client.collection("ride_requests").document(request_id)

            @firestore.transactional
            def _in_tx(transaction):
                req_snap = req_ref.get(transaction=transaction)
                if not req_snap.exists:
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail="Ride request not found",
                    )
                req = req_snap.to_dict() or {}
                trip_ref = self._client.collection("trips").document(req["trip_id"])
                trip_snap = trip_ref.get(transaction=transaction)
                trip = trip_snap.to_dict() or {}
                if trip.get("driver_id") != driver_id:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Not the trip driver",
                    )
                prev_status = req.get("status")
                if prev_status not in ("requested", "confirmed"):
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Request cannot be declined in its current state",
                    )
                if prev_status == "confirmed":
                    seats_req = max(1, int(req.get("seats_requested", 1)))
                    seats = int(trip.get("available_seats", 0))
                    total = int(trip.get("total_seats", seats + seats_req))
                    transaction.update(trip_ref, {"available_seats": min(total, seats + seats_req)})
                expires_at = ttl_expires_at()
                transaction.update(req_ref, {"status": "declined", "expires_at": expires_at})
                req["status"] = "declined"
                req["id"] = req_snap.id
                return req

            return _in_tx(tx)

        return await asyncio.to_thread(_run)

    async def reopen_ride_request_tx(
        self,
        *,
        request_id: str,
        driver_id: str,
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            tx = self._client.transaction()
            req_ref = self._client.collection("ride_requests").document(request_id)

            @firestore.transactional
            def _in_tx(transaction):
                req_snap = req_ref.get(transaction=transaction)
                if not req_snap.exists:
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail="Ride request not found",
                    )
                req = req_snap.to_dict() or {}
                trip_ref = self._client.collection("trips").document(req["trip_id"])
                trip_snap = trip_ref.get(transaction=transaction)
                trip = trip_snap.to_dict() or {}
                if trip.get("driver_id") != driver_id:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Not the trip driver",
                    )
                prev_status = req.get("status")
                if prev_status not in ("declined", "confirmed"):
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Only declined or confirmed requests can move back to pending",
                    )
                if prev_status == "confirmed":
                    seats_req = max(1, int(req.get("seats_requested", 1)))
                    seats = int(trip.get("available_seats", 0))
                    total = int(trip.get("total_seats", seats + seats_req))
                    transaction.update(trip_ref, {"available_seats": min(total, seats + seats_req)})
                transaction.update(req_ref, {"status": "requested", "expires_at": None})
                req["status"] = "requested"
                req["id"] = req_snap.id
                return req

            return _in_tx(tx)

        return await asyncio.to_thread(_run)

    async def cancel_ride_request_tx(
        self,
        *,
        request_id: str,
        passenger_id: str,
    ) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            tx = self._client.transaction()
            req_ref = self._client.collection("ride_requests").document(request_id)

            @firestore.transactional
            def _in_tx(transaction):
                req_snap = req_ref.get(transaction=transaction)
                if not req_snap.exists:
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail="Ride request not found",
                    )
                req = req_snap.to_dict() or {}
                if req.get("passenger_id") != passenger_id:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Not your ride request",
                    )
                prev_status = req.get("status")
                if prev_status not in ("requested", "confirmed"):
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Ride request cannot be cancelled in its current state",
                    )
                if prev_status == "confirmed":
                    trip_ref = self._client.collection("trips").document(req["trip_id"])
                    trip_snap = trip_ref.get(transaction=transaction)
                    if trip_snap.exists:
                        trip = trip_snap.to_dict() or {}
                        seats_req = max(1, int(req.get("seats_requested", 1)))
                        seats = int(trip.get("available_seats", 0))
                        total = int(trip.get("total_seats", seats + seats_req))
                        transaction.update(trip_ref, {"available_seats": min(total, seats + seats_req)})
                transaction.update(
                    req_ref, {"status": "cancelled", "expires_at": ttl_expires_at()}
                )
                req["status"] = "cancelled"
                req["id"] = req_snap.id
                return req

            return _in_tx(tx)

        return await asyncio.to_thread(_run)

    async def accept_rebalance_tx(
        self,
        *,
        event_id: str,
        passenger_id: str,
        selected_trip_id: str,
    ) -> dict[str, Any]:
        import uuid

        ev_snap_pre = await self.get_doc("rebalance_events", event_id)
        old_reqs_pre = (
            await self.query_eq("ride_requests", "trip_id", ev_snap_pre["cancelled_trip_id"])
            if ev_snap_pre
            else []
        )
        old_req_pre = next(
            (r for r in old_reqs_pre if r.get("passenger_id") == passenger_id), None
        )
        target_reqs_pre = await self.query_eq("ride_requests", "trip_id", selected_trip_id)
        if any(
            r.get("passenger_id") == passenger_id and r.get("status") in ("requested", "confirmed")
            for r in target_reqs_pre
        ):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="You already have an active seat on the selected trip",
            )
        notifs_pre = await self.query_eq("notifications", "user_id", passenger_id)
        notif_ids_to_read = [
            n["id"]
            for n in notifs_pre
            if not n.get("is_read")
            and n.get("payload", {}).get("rebalance_event_id") == event_id
        ]

        def _run() -> dict[str, Any]:
            ev_ref = self._client.collection("rebalance_events").document(event_id)
            new_trip_ref = self._client.collection("trips").document(selected_trip_id)
            new_req_id = str(uuid.uuid4())
            new_req_ref = self._client.collection("ride_requests").document(new_req_id)

            tx = self._client.transaction()

            @firestore.transactional
            def _in_tx(transaction):
                ev_snap = ev_ref.get(transaction=transaction)
                if not ev_snap.exists:
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail="Rebalance event not found",
                    )
                event = ev_snap.to_dict() or {}
                if event.get("passenger_id") != passenger_id:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Not your rebalance event",
                    )
                if event.get("status") == "reassigned":
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Already reassigned",
                    )

                trip_snap = new_trip_ref.get(transaction=transaction)
                if not trip_snap.exists:
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail="Alternate trip unavailable",
                    )
                new_trip = trip_snap.to_dict() or {}
                if new_trip.get("driver_id") == passenger_id:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Cannot reassign onto your own trip",
                    )
                if new_trip.get("status") != "upcoming" or new_trip.get("is_paused"):
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail="Alternate trip unavailable",
                    )
                seats = int(new_trip.get("available_seats", 0))
                if seats < 1:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail="Selected alternate trip is now full",
                    )

                transaction.update(new_trip_ref, {"available_seats": seats - 1})
                updated_count = int(event.get("reassigned_passengers", 0)) + 1
                transaction.update(
                    ev_ref,
                    {
                        "selected_trip_id": selected_trip_id,
                        "reassigned_passengers": updated_count,
                        "status": "reassigned",
                    },
                )
                if old_req_pre is not None:
                    old_req_ref = self._client.collection("ride_requests").document(
                        old_req_pre["id"]
                    )
                    transaction.update(
                        old_req_ref,
                        {"status": "reassigned", "expires_at": ttl_expires_at()},
                    )

                matched = next(
                    (
                        c
                        for c in event.get("candidate_snapshots", [])
                        if c["trip_id"] == selected_trip_id
                    ),
                    None,
                )
                match_score = matched["match_score"] if matched else 90
                detour_km = matched["detour_km"] if matched else 1.0
                transaction.set(
                    new_req_ref,
                    {
                        "id": new_req_id,
                        "trip_id": selected_trip_id,
                        "passenger_id": passenger_id,
                        "pickup_name": (
                            old_req_pre["pickup_name"] if old_req_pre else new_trip["origin_name"]
                        ),
                        "pickup_lat": (
                            old_req_pre["pickup_lat"] if old_req_pre else new_trip["origin_lat"]
                        ),
                        "pickup_lng": (
                            old_req_pre["pickup_lng"] if old_req_pre else new_trip["origin_lng"]
                        ),
                        "dropoff_name": (
                            old_req_pre["dropoff_name"]
                            if old_req_pre
                            else new_trip["destination_name"]
                        ),
                        "passenger_summary": (
                            old_req_pre.get("passenger_summary") if old_req_pre else None
                        ),
                        "match_score": match_score,
                        "route_overlap_pct": min(99, match_score + 2),
                        "time_compatibility_pct": match_score,
                        "detour_km": detour_km,
                        "estimated_saving_inr": str(new_trip.get("estimated_saving_inr", "42.00")),
                        "status": "confirmed",
                        "reassigned_from_trip_id": event["cancelled_trip_id"],
                        "created_at": utc_now_iso(),
                    },
                )
                for nid in notif_ids_to_read:
                    transaction.update(
                        self._client.collection("notifications").document(nid),
                        {"is_read": True},
                    )

                event["selected_trip_id"] = selected_trip_id
                event["reassigned_passengers"] = updated_count
                event["status"] = "reassigned"
                event["id"] = ev_snap.id
                return event

            return _in_tx(tx)

        return await asyncio.to_thread(_run)


class MemoryStore:
    """Thread/async-safe in-memory Firestore store used by pytest."""

    def __init__(self) -> None:
        self._data: dict[str, dict[str, dict[str, Any]]] = {}
        self._lock = asyncio.Lock()

    async def ping(self) -> None:
        return None

    async def get_doc(self, collection: str, doc_id: str) -> dict[str, Any] | None:
        doc = self._data.get(collection, {}).get(doc_id)
        return copy.deepcopy(doc) if doc is not None else None

    async def set_doc(self, collection: str, doc_id: str, data: dict[str, Any]) -> dict[str, Any]:
        payload = copy.deepcopy(data)
        payload["id"] = doc_id
        self._data.setdefault(collection, {})[doc_id] = payload
        return copy.deepcopy(payload)

    async def update_doc(self, collection: str, doc_id: str, fields: dict[str, Any]) -> dict[str, Any]:
        bucket = self._data.setdefault(collection, {})
        if doc_id not in bucket:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
        bucket[doc_id].update(copy.deepcopy(fields))
        return copy.deepcopy(bucket[doc_id])

    async def delete_doc(self, collection: str, doc_id: str) -> None:
        self._data.setdefault(collection, {}).pop(doc_id, None)

    async def adjust_wallet_tx(
        self,
        *,
        user_id: str,
        delta_balance_inr: float = 0.0,
        delta_pending_dues_inr: float = 0.0,
        tx_doc: dict[str, Any],
        require_non_negative: bool = False,
    ) -> dict[str, Any]:
        from decimal import Decimal, ROUND_HALF_UP

        def _q(val: Decimal) -> Decimal:
            return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

        async with self._lock:
            user_data = self._data.get("users", {}).get(user_id)
            if user_data is None:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User account not found")
            cur_bal = Decimal(str(user_data.get("wallet_balance_inr", "0.00")))
            cur_dues = Decimal(str(user_data.get("pending_dues_inr", "0.00")))
            new_bal = _q(cur_bal + Decimal(str(delta_balance_inr)))
            new_dues = max(Decimal("0.00"), _q(cur_dues + Decimal(str(delta_pending_dues_inr))))
            if require_non_negative and new_bal < Decimal("0.00"):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Insufficient wallet balance for this debit",
                )
            user_data["wallet_balance_inr"] = str(new_bal)
            user_data["pending_dues_inr"] = str(new_dues)
            ledger_payload = {
                **copy.deepcopy(tx_doc),
                "balance_after_inr": str(new_bal),
            }
            self._data.setdefault("wallet_transactions", {})[ledger_payload["id"]] = ledger_payload
            return copy.deepcopy(user_data)

    async def query_eq(self, collection: str, field: str, value: Any) -> list[dict[str, Any]]:
        bucket = self._data.get(collection, {})
        return [copy.deepcopy(d) for d in bucket.values() if d.get(field) == value]

    async def query_where(
        self,
        collection: str,
        *,
        filters: list[tuple[str, str, Any]] | None = None,
        order_by: str | None = None,
        descending: bool = False,
        limit: int | None = None,
    ) -> list[dict[str, Any]]:
        bucket = self._data.get(collection, {})
        items = []
        for doc in bucket.values():
            matched = True
            for field, op, value in filters or []:
                val = doc.get(field)
                if op == "==" and val != value:
                    matched = False
                elif op == ">=" and (val is None or val < value):
                    matched = False
                elif op == "<=" and (val is None or val > value):
                    matched = False
                elif op == "in" and val not in value:
                    matched = False
                if not matched:
                    break
            if matched:
                items.append(copy.deepcopy(doc))
        if order_by:
            items.sort(key=lambda d: str(d.get(order_by) or ""), reverse=descending)
        if limit is not None:
            items = items[:limit]
        return items

    async def get_docs_batch(
        self, collection: str, doc_ids: list[str]
    ) -> dict[str, dict[str, Any]]:
        bucket = self._data.get(collection, {})
        return {
            doc_id: copy.deepcopy(bucket[doc_id])
            for doc_id in dict.fromkeys(doc_ids)
            if doc_id in bucket
        }

    async def increment_doc(
        self,
        collection: str,
        doc_id: str,
        increments: dict[str, int | float],
        *,
        defaults: dict[str, Any] | None = None,
    ) -> None:
        bucket = self._data.setdefault(collection, {})
        doc = bucket.setdefault(doc_id, {"id": doc_id, **(defaults or {})})
        for k, v in increments.items():
            doc[k] = (doc.get(k, 0) or 0) + v

    async def commit_batch(self, operations: list[dict[str, Any]]) -> None:
        async with self._lock:
            for op in operations:
                kind = op["op"]
                if kind == "set":
                    await self.set_doc(op["collection"], op["doc_id"], op["data"])
                elif kind == "update":
                    await self.update_doc(op["collection"], op["doc_id"], op["fields"])
                elif kind == "increment":
                    await self.increment_doc(
                        op["collection"],
                        op["doc_id"],
                        op["increments"],
                        defaults=op.get("defaults"),
                    )

    async def list_all(self, collection: str) -> list[dict[str, Any]]:
        return [copy.deepcopy(d) for d in self._data.get(collection, {}).values()]

    async def create_ride_request_tx(
        self,
        *,
        trip_id: str,
        passenger_id: str,
        request_doc: dict[str, Any],
    ) -> dict[str, Any]:
        async with self._lock:
            trip = self._data.get("trips", {}).get(trip_id)
            if trip is None:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trip not found")
            if trip.get("driver_id") == passenger_id:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Cannot request a seat on your own trip",
                )
            if trip.get("status") != "upcoming":
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Trip is no longer accepting requests",
                )
            if trip.get("is_paused"):
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Bookings are currently paused for this trip",
                )
            seats_req = max(1, int(request_doc.get("seats_requested", 1)))
            if int(trip.get("available_seats", 0)) < seats_req:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="No available seats remaining on this trip",
                )
            for r in self._data.get("ride_requests", {}).values():
                if (
                    r.get("trip_id") == trip_id
                    and r.get("passenger_id") == passenger_id
                    and r.get("status") in ("requested", "confirmed")
                ):
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail="You already have an active request for this trip",
                    )
            payload = {
                **copy.deepcopy(request_doc),
                "estimated_saving_inr": str(trip.get("estimated_saving_inr", "42.00")),
            }
            self._data.setdefault("ride_requests", {})[payload["id"]] = payload
            return copy.deepcopy(payload)

    async def accept_ride_request_tx(
        self,
        *,
        request_id: str,
        driver_id: str,
    ) -> dict[str, Any]:
        async with self._lock:
            req = self._data.get("ride_requests", {}).get(request_id)
            if req is None:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ride request not found")
            trip = self._data.get("trips", {}).get(req["trip_id"])
            if trip is None:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trip not found")
            if trip.get("driver_id") != driver_id:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not the trip driver")
            if req.get("status") != "requested":
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Request is not pending")
            seats_req = max(1, int(req.get("seats_requested", 1)))
            if int(trip.get("available_seats", 0)) < seats_req:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Trip is already full")
            trip["available_seats"] = int(trip["available_seats"]) - seats_req
            req["status"] = "confirmed"
            return copy.deepcopy(req)

    async def decline_ride_request_tx(
        self,
        *,
        request_id: str,
        driver_id: str,
    ) -> dict[str, Any]:
        async with self._lock:
            req = self._data.get("ride_requests", {}).get(request_id)
            if req is None:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ride request not found")
            trip = self._data.get("trips", {}).get(req["trip_id"])
            if trip is None or trip.get("driver_id") != driver_id:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not the trip driver")
            prev_status = req.get("status")
            if prev_status not in ("requested", "confirmed"):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Request cannot be declined in its current state",
                )
            if prev_status == "confirmed":
                seats_req = max(1, int(req.get("seats_requested", 1)))
                seats = int(trip.get("available_seats", 0))
                total = int(trip.get("total_seats", seats + seats_req))
                trip["available_seats"] = min(total, seats + seats_req)
            req["status"] = "declined"
            req["expires_at"] = ttl_expires_at()
            return copy.deepcopy(req)

    async def reopen_ride_request_tx(
        self,
        *,
        request_id: str,
        driver_id: str,
    ) -> dict[str, Any]:
        async with self._lock:
            req = self._data.get("ride_requests", {}).get(request_id)
            if req is None:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ride request not found")
            trip = self._data.get("trips", {}).get(req["trip_id"])
            if trip is None or trip.get("driver_id") != driver_id:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not the trip driver")
            prev_status = req.get("status")
            if prev_status not in ("declined", "confirmed"):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Only declined or confirmed requests can move back to pending",
                )
            if prev_status == "confirmed":
                seats_req = max(1, int(req.get("seats_requested", 1)))
                seats = int(trip.get("available_seats", 0))
                total = int(trip.get("total_seats", seats + seats_req))
                trip["available_seats"] = min(total, seats + seats_req)
            req["status"] = "requested"
            req["expires_at"] = None
            return copy.deepcopy(req)

    async def cancel_ride_request_tx(
        self,
        *,
        request_id: str,
        passenger_id: str,
    ) -> dict[str, Any]:
        async with self._lock:
            req = self._data.get("ride_requests", {}).get(request_id)
            if req is None:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ride request not found")
            if req.get("passenger_id") != passenger_id:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not your ride request")
            prev_status = req.get("status")
            if prev_status not in ("requested", "confirmed"):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Ride request cannot be cancelled in its current state",
                )
            if prev_status == "confirmed":
                trip = self._data.get("trips", {}).get(req["trip_id"])
                if trip is not None:
                    seats_req = max(1, int(req.get("seats_requested", 1)))
                    seats = int(trip.get("available_seats", 0))
                    total = int(trip.get("total_seats", seats + seats_req))
                    trip["available_seats"] = min(total, seats + seats_req)
            req["status"] = "cancelled"
            req["expires_at"] = ttl_expires_at()
            return copy.deepcopy(req)

    async def accept_rebalance_tx(
        self,
        *,
        event_id: str,
        passenger_id: str,
        selected_trip_id: str,
    ) -> dict[str, Any]:
        import uuid

        async with self._lock:
            event = self._data.get("rebalance_events", {}).get(event_id)
            if event is None:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Rebalance event not found")
            if event.get("passenger_id") != passenger_id:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not your rebalance event")
            if event.get("status") == "reassigned":
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Already reassigned")

            new_trip = self._data.get("trips", {}).get(selected_trip_id)
            if new_trip is None or new_trip.get("status") != "upcoming":
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Alternate trip unavailable")
            if int(new_trip.get("available_seats", 0)) < 1:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Selected alternate trip is now full",
                )

            new_trip["available_seats"] = int(new_trip["available_seats"]) - 1
            old_req = next(
                (
                    r
                    for r in self._data.get("ride_requests", {}).values()
                    if r.get("trip_id") == event["cancelled_trip_id"]
                    and r.get("passenger_id") == passenger_id
                ),
                None,
            )
            if old_req is not None:
                old_req["status"] = "reassigned"

            matched = next(
                (c for c in event.get("candidate_snapshots", []) if c["trip_id"] == selected_trip_id),
                None,
            )
            match_score = matched["match_score"] if matched else 90
            detour_km = matched["detour_km"] if matched else 1.0
            new_req_id = str(uuid.uuid4())
            self._data.setdefault("ride_requests", {})[new_req_id] = {
                "id": new_req_id,
                "trip_id": selected_trip_id,
                "passenger_id": passenger_id,
                "pickup_name": old_req["pickup_name"] if old_req else new_trip["origin_name"],
                "pickup_lat": old_req["pickup_lat"] if old_req else new_trip["origin_lat"],
                "pickup_lng": old_req["pickup_lng"] if old_req else new_trip["origin_lng"],
                "dropoff_name": old_req["dropoff_name"] if old_req else new_trip["destination_name"],
                "match_score": match_score,
                "route_overlap_pct": min(99, match_score + 2),
                "time_compatibility_pct": match_score,
                "detour_km": detour_km,
                "estimated_saving_inr": str(new_trip.get("estimated_saving_inr", "42.00")),
                "status": "confirmed",
                "reassigned_from_trip_id": event["cancelled_trip_id"],
                "created_at": utc_now_iso(),
            }

            event["selected_trip_id"] = selected_trip_id
            event["reassigned_passengers"] = int(event.get("reassigned_passengers", 0)) + 1
            event["status"] = "reassigned"

            for n in self._data.get("notifications", {}).values():
                if (
                    n.get("user_id") == passenger_id
                    and not n.get("is_read")
                    and n.get("payload", {}).get("rebalance_event_id") == event_id
                ):
                    n["is_read"] = True

            return copy.deepcopy(event)


_store_instance: StoreProtocol | None = None


def get_store() -> StoreProtocol:
    """FastAPI dependency returning the singleton Cloud Firestore store."""
    global _store_instance
    if _store_instance is None:
        _store_instance = FirestoreStore()
    return _store_instance
