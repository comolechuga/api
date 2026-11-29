"""Bearer token verification and per-route scopes.

The API validates Auth0 access tokens itself: the caller is the token's `sub`.
Routes declare the scopes they need with
`Security(get_current_user, scopes=[...])`. Public routes that want to know who
calls, when a token is sent, use `get_optional_user`.
"""

from functools import lru_cache
from typing import Annotated, Any

import jwt
from fastapi import Depends, HTTPException, Request
from fastapi.security import OAuth2AuthorizationCodeBearer, SecurityScopes
from pydantic import BaseModel

from .config import Settings, get_settings

SCOPES = {
    "orders:read": "Read your orders",
    "orders:write": "Create orders",
}

# Auth0's authorization code flow. The URLs and scopes only describe the flow
# in OpenAPI, so that Swagger UI at /docs can sign in; the API itself only reads
# the bearer token.
oauth2_scheme = OAuth2AuthorizationCodeBearer(
    authorizationUrl=f"{get_settings().auth0_issuer}authorize",
    tokenUrl=f"{get_settings().auth0_issuer}oauth/token",
    scopes=SCOPES,
)
# The same scheme, but a missing token is not an error.
optional_oauth2_scheme = OAuth2AuthorizationCodeBearer(
    authorizationUrl=f"{get_settings().auth0_issuer}authorize",
    tokenUrl=f"{get_settings().auth0_issuer}oauth/token",
    scopes=SCOPES,
    auto_error=False,
)


class User(BaseModel):
    """The authenticated caller, derived only from a verified token."""

    sub: str
    client_id: str
    """`client_id` (RFC 9068), falling back to `azp`."""
    actor_chain: list[str]
    """`act.sub` values of an On-Behalf-Of token, from the outermost to the innermost."""
    scopes: list[str]

    @property
    def original_actor(self) -> str | None:
        """The original client behind a delegation chain, e.g. ChatGPT."""
        return self.actor_chain[-1] if self.actor_chain else None


@lru_cache
def get_jwks_client() -> jwt.PyJWKClient:
    return jwt.PyJWKClient(f"{get_settings().auth0_issuer}.well-known/jwks.json")


def actor_chain(claims: dict[str, Any]) -> list[str]:
    """Walks a nested RFC 8693 `act` claim: `{sub, act: {sub, act: ...}}`."""
    chain: list[str] = []
    act = claims.get("act")
    while isinstance(act, dict) and len(chain) < 10:  # bounded against odd tokens
        if isinstance(act.get("sub"), str):
            chain.append(act["sub"])
        act = act.get("act")
    return chain


def verify_token(token: str, jwks_client: jwt.PyJWKClient, settings: Settings) -> User:
    """Verifies signature (RS256), issuer, audience and expiry. Invalid is 401."""
    try:
        signing_key = jwks_client.get_signing_key_from_jwt(token)
        claims = jwt.decode(
            token,
            signing_key.key,
            algorithms=["RS256"],
            audience=settings.auth0_audience,
            issuer=settings.auth0_issuer,
            options={"require": ["exp", "sub"]},
        )
    except jwt.PyJWKClientConnectionError:
        raise  # Auth0 unreachable: a server error, not the caller's fault.
    except jwt.PyJWTError:
        raise HTTPException(
            status_code=401,
            detail="Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"},
        ) from None

    return User(
        sub=claims["sub"],
        client_id=claims.get("client_id") or claims.get("azp") or "",
        actor_chain=actor_chain(claims),
        scopes=claims.get("scope", "").split(),
    )


def get_current_user(
    security_scopes: SecurityScopes,
    request: Request,
    token: Annotated[str, Depends(oauth2_scheme)],
    jwks_client: Annotated[jwt.PyJWKClient, Depends(get_jwks_client)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> User:
    user = verify_token(token, jwks_client, settings)
    request.state.user = user  # for the request log

    # Unlike the FastAPI tutorial, a missing scope is 403, not 401: RFC 6750
    # reserves 401 for a missing or invalid token.
    for scope in security_scopes.scopes:
        if scope not in user.scopes:
            raise HTTPException(
                status_code=403,
                detail="Not enough permissions",
                headers={
                    "WWW-Authenticate": (
                        f'Bearer error="insufficient_scope", scope="{security_scopes.scope_str}"'
                    )
                },
            )
    return user


def get_optional_user(
    request: Request,
    token: Annotated[str | None, Depends(optional_oauth2_scheme)],
    jwks_client: Annotated[jwt.PyJWKClient, Depends(get_jwks_client)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> User | None:
    """The caller when a token is sent, else None. A token that is sent must be
    valid (401 otherwise, as RFC 6750 requires); no scope is needed."""
    if token is None:
        return None
    user = verify_token(token, jwks_client, settings)
    request.state.user = user  # for the request log
    return user
