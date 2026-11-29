from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from ..auth import User, get_optional_user
from ..models import Price, Prices
from ..prices import CITIES, VARIETIES, resolve_city, unit_price

router = APIRouter(prefix="/v1", tags=["prices"])


@router.get("/cities")
def list_cities() -> list[str]:
    return CITIES


@router.get("/prices")
def get_prices(city: str, user: Annotated[User | None, Depends(get_optional_user)]) -> Prices:
    """Unit prices for every variety. `city` ignores case, accents and extra spaces.

    Public. When a token is sent, the request log records who searched (for
    example ChatGPT through the MCP), so the token must be valid.
    """
    canonical = resolve_city(city)
    if canonical is None:
        raise unknown_city(city)
    return Prices(
        city=canonical,
        prices=[Price(variety=v, unit_price=unit_price(canonical, v)) for v in VARIETIES],
    )


def unknown_city(city: str) -> HTTPException:
    return HTTPException(
        status_code=404,
        detail=f'Unknown city "{city}". Supported cities: {", ".join(CITIES)}.',
    )
