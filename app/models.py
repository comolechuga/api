from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

from .prices import Variety

OrderStatus = Literal["pending", "shipped", "delivered"]


class Price(BaseModel):
    variety: Variety
    unit_price: int
    """Unit price in CLP."""


class Prices(BaseModel):
    city: str
    """Canonical city name."""
    currency: Literal["CLP"] = "CLP"
    prices: list[Price]


class OrderCreate(BaseModel):
    city: str = Field(min_length=1, max_length=100)
    """Resolved ignoring case, accents and extra spaces."""
    variety: Variety
    quantity: int = Field(ge=1, le=50)
    address: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=200)]


class CreatedBy(BaseModel):
    """Which client placed the order, from the access token."""

    client_id: str
    """Token `client_id` (or `azp`): the SPA or the MCP OBO client."""
    actor: str | None = None
    """Innermost `act.sub`: the original client behind a delegation, e.g. ChatGPT."""


class Order(BaseModel):
    id: str
    city: str
    variety: Variety
    quantity: int
    address: str
    unit_price: int
    shipping_fee: int
    total: int
    """`unit_price * quantity + shipping_fee`."""
    currency: Literal["CLP"] = "CLP"
    status: OrderStatus
    """Derived from age: pending → shipped (5 min) → delivered (30 min)."""
    created_at: datetime
    created_by: CreatedBy
