from fastapi import APIRouter, HTTPException

from ..models import Price, Prices
from ..prices import CITIES, VARIETIES, resolve_city, unit_price

router = APIRouter(prefix="/v1", tags=["prices"])


@router.get("/cities")
def list_cities() -> list[str]:
    return CITIES


@router.get("/prices")
def get_prices(city: str) -> Prices:
    """Unit prices for every variety. `city` ignores case, accents and extra spaces."""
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
