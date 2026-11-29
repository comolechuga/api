import json
import re

import jwt
import pytest

from .conftest import auth, make_token, other_key

valid_order = {
    "city": "santiago",
    "variety": "costina",
    "quantity": 2,
    "address": "Av. Siempre Viva 742",
}

# --- Public routes ------------------------------------------------------------


def test_healthz(client):
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_cities(client):
    cities = client.get("/v1/cities").json()
    assert "Santiago" in cities
    assert "Valparaíso" in cities


def test_prices_resolve_the_city_ignoring_case_accents_and_spaces(client):
    response = client.get("/v1/prices", params={"city": "  valparaiso "})
    assert response.status_code == 200
    body = response.json()
    assert body["city"] == "Valparaíso"
    assert body["currency"] == "CLP"
    assert [p["variety"] for p in body["prices"]] == [
        "escarola",
        "costina",
        "hidroponica",
        "morada",
    ]
    assert all(isinstance(p["unit_price"], int) for p in body["prices"])


def test_unknown_city_is_404_listing_the_cities(client):
    response = client.get("/v1/prices", params={"city": "Gotham"})
    assert response.status_code == 404
    assert "Santiago" in response.json()["detail"]


def test_prices_without_city_is_422(client):
    assert client.get("/v1/prices").status_code == 422


def test_cities_ignore_tokens_even_invalid_ones(client):
    assert client.get("/v1/cities", headers=auth("garbage")).status_code == 200
    assert client.get("/v1/cities", headers=auth(make_token(aud="https://x"))).status_code == 200


def test_prices_record_the_caller_when_a_valid_token_is_sent(client, capsys):
    obo = make_token(
        sub="auth0|searcher",
        scope="orders:read",
        client_id="mcp-obo-client",
        act={"sub": "mcp-obo-client", "act": {"sub": "chatgpt-client"}},
    )
    assert client.get("/v1/prices?city=Santiago", headers=auth(obo)).status_code == 200
    no_scope = auth(make_token(scope=""))
    assert client.get("/v1/prices?city=Santiago", headers=no_scope).status_code == 200

    lines = capsys.readouterr().out.splitlines()
    entries = [json.loads(line) for line in lines if line.startswith("{")]
    searches = [e for e in entries if e["path"] == "/v1/prices"]
    assert searches[0]["sub"] == "auth0|searcher"
    assert searches[0]["actor_chain"] == ["mcp-obo-client", "chatgpt-client"]


def test_prices_reject_an_invalid_token(client):
    for token in ["garbage", make_token(aud="https://other"), make_token(expires_in=-60)]:
        response = client.get("/v1/prices?city=Santiago", headers=auth(token))
        assert response.status_code == 401
        assert response.headers["www-authenticate"] == "Bearer"


def test_openapi_describes_every_route_and_its_scopes(client):
    doc = client.get("/openapi.json").json()
    assert sorted(doc["paths"]) == [
        "/healthz",
        "/v1/cities",
        "/v1/orders",
        "/v1/orders/{order_id}",
        "/v1/prices",
    ]
    assert doc["paths"]["/v1/orders"]["post"]["security"] == [
        {"OAuth2AuthorizationCodeBearer": ["orders:write"]}
    ]
    assert doc["paths"]["/v1/orders"]["get"]["security"] == [
        {"OAuth2AuthorizationCodeBearer": ["orders:read"]}
    ]
    assert doc["paths"]["/v1/prices"]["get"]["security"] == [{"OAuth2AuthorizationCodeBearer": []}]
    assert "security" not in doc["paths"]["/v1/cities"]["get"]
    flow = doc["components"]["securitySchemes"]["OAuth2AuthorizationCodeBearer"]["flows"]
    assert flow["authorizationCode"]["authorizationUrl"] == (
        "https://comolechuga-dev.us.auth0.com/authorize"
    )
    assert sorted(flow["authorizationCode"]["scopes"]) == ["orders:read", "orders:write"]


@pytest.mark.parametrize("path", ["/docs", "/redoc"])
def test_docs_load_only_self_hosted_assets(client, path):
    response = client.get(path)
    assert response.status_code == 200
    urls = re.findall(r'(?:src|href)="([^"]+)"', response.text)
    assert urls
    assert all(url.startswith("/static/") for url in urls), urls
    for url in urls:
        assert client.get(url).status_code == 200


def test_swagger_ui_signs_in_with_pkce_for_this_api(client):
    page = client.get("/docs").text
    assert '"usePkceWithAuthorizationCodeGrant": true' in page
    assert '"audience": "https://api.comolechuga.cl"' in page
    assert "clientSecret" not in page
    assert client.get("/docs/oauth2-redirect").status_code == 200


def test_unknown_route_is_404(client):
    response = client.get("/nope")
    assert response.status_code == 404
    assert response.json() == {"detail": "Not Found"}


# --- 401 / 403 ----------------------------------------------------------------


def test_no_token_is_401(client):
    response = client.get("/v1/orders")
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
    assert response.json() == {"detail": "Not authenticated"}


@pytest.mark.parametrize(
    "token",
    [
        pytest.param("not-a-jwt", id="garbage"),
        pytest.param(make_token(aud="https://mcp.comolechuga.cl/mcp"), id="other-audience"),
        pytest.param(make_token(iss="https://evil.example/"), id="other-issuer"),
        pytest.param(make_token(expires_in=-60), id="expired"),
        pytest.param(make_token(key=other_key), id="bad-signature"),
        pytest.param(make_token(sub=None), id="no-sub"),
        pytest.param(
            jwt.encode(
                {"sub": "auth0|alice", "scope": "orders:read"},
                "x" * 32,
                algorithm="HS256",
                headers={"kid": "test-key"},
            ),
            id="hs256",
        ),
    ],
)
def test_invalid_token_is_401(client, token):
    response = client.get("/v1/orders", headers=auth(token))
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
    assert response.json() == {"detail": "Could not validate credentials"}


def test_other_authorization_schemes_are_401(client):
    response = client.get("/v1/orders", headers={"Authorization": "Basic abc"})
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_missing_scope_is_403_naming_the_scope(client):
    response = client.post(
        "/v1/orders", json=valid_order, headers=auth(make_token(scope="orders:read"))
    )
    assert response.status_code == 403
    assert response.headers["www-authenticate"] == (
        'Bearer error="insufficient_scope", scope="orders:write"'
    )
    response = client.get("/v1/orders", headers=auth(make_token(scope="orders:write")))
    assert response.status_code == 403
    assert 'scope="orders:read"' in response.headers["www-authenticate"]


# --- Orders -------------------------------------------------------------------


def test_create_list_and_get_orders_owned_by_sub(client):
    alice = auth(make_token(sub="auth0|owner-a"))
    bob = auth(make_token(sub="auth0|owner-b"))

    created = client.post("/v1/orders", json=valid_order, headers=alice)
    assert created.status_code == 201
    order = created.json()
    assert order["city"] == "Santiago"
    assert order["status"] == "pending"
    assert order["total"] == order["unit_price"] * 2 + 2990
    assert order["created_by"] == {"client_id": "spa-client", "actor": None}

    second = client.post("/v1/orders", json={**valid_order, "city": "Temuco"}, headers=alice).json()

    assert [o["id"] for o in client.get("/v1/orders", headers=alice).json()] == [
        second["id"],
        order["id"],
    ]
    assert client.get("/v1/orders?status=delivered", headers=alice).json() == []
    assert len(client.get("/v1/orders?status=pending", headers=alice).json()) == 2

    fetched = client.get(f"/v1/orders/{order['id']}", headers=alice)
    assert fetched.status_code == 200
    assert fetched.json()["id"] == order["id"]

    # Bob cannot see Alice's orders.
    foreign = client.get(f"/v1/orders/{order['id']}", headers=bob)
    assert foreign.status_code == 404
    assert foreign.json() == {"detail": "Order not found"}
    assert client.get("/v1/orders", headers=bob).json() == []
    assert client.get("/v1/orders/does-not-exist", headers=alice).status_code == 404


def test_records_the_client_and_the_original_actor_of_an_obo_token(client, capsys):
    token = make_token(
        sub="auth0|delegated",
        client_id=None,
        azp="mcp-obo-client",
        act={"sub": "mcp-obo-client", "act": {"sub": "chatgpt-client"}},
    )
    response = client.post("/v1/orders", json=valid_order, headers=auth(token))
    assert response.status_code == 201
    assert response.json()["created_by"] == {
        "client_id": "mcp-obo-client",
        "actor": "chatgpt-client",
    }

    output = capsys.readouterr().out
    entries = [json.loads(line) for line in output.splitlines() if line.startswith("{")]
    entry = next(e for e in entries if e["method"] == "POST" and e["path"] == "/v1/orders")
    assert entry["status"] == 201
    assert entry["sub"] == "auth0|delegated"
    assert entry["client_id"] == "mcp-obo-client"
    assert entry["actor_chain"] == ["mcp-obo-client", "chatgpt-client"]
    assert token not in output, "tokens are never logged"


@pytest.mark.parametrize(
    "body",
    [
        {**valid_order, "quantity": 0},
        {**valid_order, "quantity": 51},
        {**valid_order, "quantity": 1.5},
        {**valid_order, "variety": "iceberg"},
        {**valid_order, "address": "abc"},
        {**valid_order, "address": "x" * 201},
        {"city": "Santiago"},
    ],
)
def test_invalid_orders_are_422(client, body):
    response = client.post("/v1/orders", json=body, headers=auth(make_token()))
    assert response.status_code == 422
    assert isinstance(response.json()["detail"], list)


def test_invalid_json_and_status_are_422(client):
    headers = {**auth(make_token()), "Content-Type": "application/json"}
    assert client.post("/v1/orders", content="{not json", headers=headers).status_code == 422
    assert client.get("/v1/orders?status=lost", headers=headers).status_code == 422


def test_order_for_an_unknown_city_is_404(client):
    response = client.post(
        "/v1/orders", json={**valid_order, "city": "Gotham"}, headers=auth(make_token())
    )
    assert response.status_code == 404
    assert "Supported cities" in response.json()["detail"]


# --- CORS ---------------------------------------------------------------------


def test_cors_preflight_from_the_web_origin(client):
    response = client.options(
        "/v1/orders",
        headers={
            "Origin": "https://comolechuga.cl",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "authorization, content-type",
        },
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "https://comolechuga.cl"
    assert "POST" in response.headers["access-control-allow-methods"]


def test_cors_other_origins_get_no_allow_origin_header(client):
    response = client.get("/v1/cities", headers={"Origin": "https://evil.example"})
    assert response.status_code == 200
    assert "access-control-allow-origin" not in response.headers
    local = client.get("/v1/cities", headers={"Origin": "http://localhost:5173"})
    assert local.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert "www-authenticate" in local.headers["access-control-expose-headers"].lower()
