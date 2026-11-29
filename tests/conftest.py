import os
import time
from collections.abc import Iterator
from typing import Any

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

# Settings are read when the app is imported; tests replace the store below.
os.environ.setdefault("FIRESTORE_DATABASE_ID", "unused")

from app.auth import get_jwks_client  # noqa: E402
from app.main import app  # noqa: E402
from app.orders import MemoryOrderStore, get_order_store  # noqa: E402

ISSUER = "https://comolechuga-dev.us.auth0.com/"
AUDIENCE = "https://api.comolechuga.cl"

signing_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
other_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)


class FakeJWKSClient:
    """Serves the test public key as Auth0's JWKS would, by `kid`."""

    def get_signing_key_from_jwt(self, token: str) -> jwt.PyJWK:
        if jwt.get_unverified_header(token).get("kid") != "test-key":
            raise jwt.PyJWKClientError("Unable to find a signing key that matches")
        return jwt.PyJWK.from_dict(
            {
                **jwt.algorithms.RSAAlgorithm.to_jwk(signing_key.public_key(), as_dict=True),
                "kid": "test-key",
                "alg": "RS256",
            }
        )


def make_token(
    sub: str = "auth0|alice",
    scope: str = "orders:read orders:write",
    key: Any = signing_key,
    expires_in: int = 300,
    **claims: Any,
) -> str:
    now = int(time.time())
    payload = {
        "iss": ISSUER,
        "aud": [AUDIENCE, f"{ISSUER}userinfo"],
        "sub": sub,
        "iat": now,
        "exp": now + expires_in,
        "scope": scope,
        "client_id": "spa-client",
        **claims,
    }
    payload = {name: value for name, value in payload.items() if value is not None}
    return jwt.encode(payload, key, algorithm="RS256", headers={"kid": "test-key"})


def auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def client() -> Iterator[TestClient]:
    app.dependency_overrides[get_jwks_client] = FakeJWKSClient
    store = MemoryOrderStore()
    app.dependency_overrides[get_order_store] = lambda: store
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()
