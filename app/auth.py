"""Bearer token verification and per-route scopes.

The API validates Auth0 access tokens itself: the caller is the token's `sub`.
Routes declare the scopes they need with
`Security(get_current_user, scopes=[...])`.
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


def get_current_user(
    security_scopes: SecurityScopes,
    request: Request,
    token: Annotated[str, Depends(oauth2_scheme)],
    jwks_client: Annotated[jwt.PyJWKClient, Depends(get_jwks_client)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> User:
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

    user = User(
        sub=claims["sub"],
        client_id=claims.get("client_id") or claims.get("azp") or "",
        actor_chain=actor_chain(claims),
        scopes=claims.get("scope", "").split(),
    )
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
