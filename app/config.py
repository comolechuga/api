from functools import lru_cache

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Read from environment variables, e.g. `AUTH0_ISSUER` for `auth0_issuer`."""

    auth0_issuer: str = "https://comolechuga-dev.us.auth0.com/"
    """Auth0 issuer, with trailing slash."""
    auth0_audience: str = "https://api.comolechuga.cl"
    """Expected `aud` of access tokens."""
    cors_origins: list[str] = ["https://comolechuga.cl", "http://localhost:5173"]
    """Origins allowed by CORS, as a JSON list."""
    firestore_database_id: str
    docs_client_id: str | None = None
    """Auth0 client of the Swagger UI at /docs. Without it, /docs cannot sign in."""


@lru_cache
def get_settings() -> Settings:
    return Settings()
