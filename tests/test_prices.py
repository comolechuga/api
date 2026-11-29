import json
from pathlib import Path

from app.prices import CITIES, VARIETIES, resolve_city, unit_price


def test_resolve_city_ignores_case_accents_and_extra_spaces():
    assert resolve_city("valparaiso") == "Valparaíso"
    assert resolve_city("  VIÑA   DEL mar ") == "Viña del Mar"
    assert resolve_city("Gotham") is None


def test_prices_are_deterministic_and_rounded_to_10_clp():
    for variety in VARIETIES:
        price = unit_price("Santiago", variety)
        assert price == unit_price("santiago", variety)
        assert price % 10 == 0
        assert price > 0


def test_prices_match_the_reference_table():
    """The table was produced by the first (TypeScript) implementation."""
    table = json.loads((Path(__file__).parent / "reference_prices.json").read_text())
    assert [row["city"] for row in table] == CITIES
    for row in table:
        for price in row["prices"]:
            assert unit_price(row["city"], price["variety"]) == price["unit_price"], row["city"]
