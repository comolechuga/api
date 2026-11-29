from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Security

from ..auth import User, get_current_user
from ..models import CreatedBy, Order, OrderCreate, OrderStatus
from ..orders import OrderStore, get_order_store
from ..prices import resolve_city
from .prices import unknown_city

router = APIRouter(prefix="/v1", tags=["orders"])


@router.get("/orders")
def list_orders(
    user: Annotated[User, Security(get_current_user, scopes=["orders:read"])],
    store: Annotated[OrderStore, Depends(get_order_store)],
    status: OrderStatus | None = None,
) -> list[Order]:
    """The caller's orders, newest first."""
    return store.list(user.sub, status)


@router.get("/orders/{order_id}")
def get_order(
    order_id: str,
    user: Annotated[User, Security(get_current_user, scopes=["orders:read"])],
    store: Annotated[OrderStore, Depends(get_order_store)],
) -> Order:
    """Another user's order is 404, like a missing one."""
    order = store.get(user.sub, order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found")
    return order


@router.post("/orders", status_code=201)
def create_order(
    order: OrderCreate,
    user: Annotated[User, Security(get_current_user, scopes=["orders:write"])],
    store: Annotated[OrderStore, Depends(get_order_store)],
) -> Order:
    city = resolve_city(order.city)
    if city is None:
        raise unknown_city(order.city)
    created_by = CreatedBy(client_id=user.client_id, actor=user.original_actor)
    return store.create(user.sub, order.model_copy(update={"city": city}), created_by)
