import os
import uuid
from datetime import UTC, datetime, timedelta

import pytest

from app.models import CreatedBy, OrderCreate
from app.orders import (
    SHIPPING_FEE_CLP,
    FirestoreOrderStore,
    MemoryOrderStore,
    new_record,
    status_for,
    to_order,
)
from app.prices import unit_price

order = OrderCreate(city="Santiago", variety="costina", quantity=3, address="Av. Siempre Viva 742")
start = datetime(2026, 1, 1, tzinfo=UTC)


def test_status_advances_with_age():
    def at(minutes: float) -> datetime:
        return start + timedelta(minutes=minutes)

    assert status_for(start, at(0)) == "pending"
    assert status_for(start, at(4.9)) == "pending"
    assert status_for(start, at(5)) == "shipped"
    assert status_for(start, at(30)) == "delivered"


def test_orders_are_priced_with_the_city_unit_price_plus_shipping():
    record = new_record(order, CreatedBy(client_id="spa"), start)
    assert record["unit_price"] == unit_price("Santiago", "costina")
    assert record["total"] == record["unit_price"] * 3 + SHIPPING_FEE_CLP
    assert record["created_by"] == {"client_id": "spa"}
    assert to_order("abc", record, start).currency == "CLP"


def test_memory_store_lists_newest_first_and_filters_by_status():
    now = start
    store = MemoryOrderStore(clock=lambda: now)
    old = store.create("alice", order, CreatedBy(client_id="spa"))
    now = start + timedelta(minutes=10)
    recent = store.create("alice", order, CreatedBy(client_id="mcp", actor="chatgpt"))

    assert [o.id for o in store.list("alice")] == [recent.id, old.id]
    assert [o.id for o in store.list("alice", "shipped")] == [old.id]
    assert store.list("bob") == []
    assert store.get("bob", old.id) is None
    assert store.get("alice", recent.id).created_by.actor == "chatgpt"


@pytest.mark.skipif(
    "FIRESTORE_EMULATOR_HOST" not in os.environ,
    reason="needs the Firestore emulator: docker compose up -d firestore",
)
def test_firestore_store_keeps_orders_per_user_newest_first():
    os.environ.setdefault("GOOGLE_CLOUD_PROJECT", "lettuce-mcp")
    store = FirestoreOrderStore(f"test-{uuid.uuid4().hex[:8]}")
    alice, bob = f"auth0|alice-{uuid.uuid4()}", f"auth0|bob-{uuid.uuid4()}"

    first = store.create(alice, order, CreatedBy(client_id="spa"))
    second = store.create(
        alice,
        order.model_copy(update={"city": "Temuco"}),
        CreatedBy(client_id="mcp-obo", actor="chatgpt"),
    )
    bobs = store.create(bob, order.model_copy(update={"city": "Arica"}), CreatedBy(client_id="spa"))

    assert first.status == "pending"
    assert first.total == unit_price("Santiago", "costina") * 3 + SHIPPING_FEE_CLP
    assert [o.id for o in store.list(alice)] == [second.id, first.id]
    assert store.list(alice, "delivered") == []
    assert len(store.list(bob)) == 1
    assert store.get(alice, second.id).created_by == CreatedBy(client_id="mcp-obo", actor="chatgpt")
    assert store.get(alice, first.id).created_by == CreatedBy(client_id="spa")
    assert store.get(alice, bobs.id) is None, "another user's order is not visible"
    assert store.get(alice, "../x") is None
