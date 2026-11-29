"""Mock lettuce prices. Values are invented but deterministic per city, so the
same question always gets the same answer."""

import math
import re
import unicodedata
from typing import Literal, get_args

Variety = Literal["escarola", "costina", "hidroponica", "morada"]
VARIETIES: tuple[Variety, ...] = get_args(Variety)

CITIES = [
    "Arica",
    "Iquique",
    "Antofagasta",
    "Calama",
    "Copiapó",
    "La Serena",
    "Valparaíso",
    "Viña del Mar",
    "Santiago",
    "Rancagua",
    "Talca",
    "Chillán",
    "Concepción",
    "Temuco",
    "Valdivia",
    "Osorno",
    "Puerto Montt",
    "Coyhaique",
    "Punta Arenas",
]

BASE_PRICE_CLP: dict[Variety, int] = {
    "escarola": 900,
    "costina": 1000,
    "hidroponica": 1300,
    "morada": 1500,
}


def normalize(text: str) -> str:
    """Lowercase, without accents and with single spaces."""
    decomposed = unicodedata.normalize("NFD", text)
    without_accents = "".join(char for char in decomposed if not unicodedata.combining(char))
    return re.sub(r"\s+", " ", without_accents.lower().strip())


CITY_BY_KEY = {normalize(city): city for city in CITIES}


def resolve_city(text: str) -> str | None:
    """Returns the canonical city name, or None if the city is not supported."""
    return CITY_BY_KEY.get(normalize(text))


def fnv1a(text: str) -> int:
    """FNV-1a 32-bit hash."""
    h = 0x811C9DC5
    for char in text:
        h ^= ord(char)
        h = (h * 0x01000193) & 0xFFFFFFFF
    return h


def unit_price(city: str, variety: Variety) -> int:
    # City factor between 0.80 and 1.39, rounded to the nearest 10 CLP
    # (half up, like JavaScript's Math.round, which priced the first orders).
    factor = 0.8 + (fnv1a(f"{normalize(city)}:{variety}") % 60) / 100
    return math.floor(BASE_PRICE_CLP[variety] * factor / 10 + 0.5) * 10
