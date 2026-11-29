import json
import time
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.docs import (
    get_redoc_html,
    get_swagger_ui_html,
    get_swagger_ui_oauth2_redirect_html,
)
from fastapi.staticfiles import StaticFiles

from .auth import SCOPES
from .config import get_settings
from .routers import orders, prices

settings = get_settings()

# The docs UIs are served below with self-hosted assets.
app = FastAPI(
    title="comolechuga API",
    summary="Lettuce prices (public) and the caller's orders (Auth0 scopes).",
    docs_url=None,
    redoc_url=None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["GET", "POST"],
    allow_headers=["authorization", "content-type"],
    expose_headers=["www-authenticate"],
)

app.include_router(prices.router)
app.include_router(orders.router)


@app.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok"}


# --- Documentation ------------------------------------------------------------
# "Custom Docs UI Static Assets" from the FastAPI docs: Swagger UI and ReDoc are
# served from this API instead of a CDN, because Swagger UI holds the signed-in
# user's access token. Swagger UI signs in with Auth0 (authorization code +
# PKCE, public client, no secret) and asks for a token for this API.

app.mount("/static", StaticFiles(directory=Path(__file__).parent / "static"), name="static")


@app.get("/docs", include_in_schema=False)
def swagger_ui_html():
    return get_swagger_ui_html(
        openapi_url=app.openapi_url,
        title=f"{app.title} - Swagger UI",
        oauth2_redirect_url=app.swagger_ui_oauth2_redirect_url,
        swagger_js_url="/static/swagger-ui-bundle.js",
        swagger_css_url="/static/swagger-ui.css",
        swagger_favicon_url="/static/favicon.png",
        init_oauth={
            "clientId": settings.docs_client_id,
            "usePkceWithAuthorizationCodeGrant": True,
            "scopes": " ".join(SCOPES),
            "additionalQueryStringParams": {"audience": settings.auth0_audience},
        },
        # No spec validator badge: it would send the spec URL to swagger.io.
        swagger_ui_parameters={"validatorUrl": None},
    )


@app.get(app.swagger_ui_oauth2_redirect_url, include_in_schema=False)
def swagger_ui_redirect():
    return get_swagger_ui_oauth2_redirect_html()


@app.get("/redoc", include_in_schema=False)
def redoc_html():
    return get_redoc_html(
        openapi_url=app.openapi_url,
        title=f"{app.title} - ReDoc",
        redoc_js_url="/static/redoc.standalone.js",
        redoc_favicon_url="/static/favicon.png",
        with_google_fonts=False,
    )


@app.middleware("http")
async def log_request(request: Request, call_next):
    """One JSON line per request, in the Cloud Logging format.

    Records who acted (`sub`, client, On-Behalf-Of chain); never tokens or bodies.
    """
    started = time.perf_counter()
    response = await call_next(request)
    user = getattr(request.state, "user", None)
    entry = {
        "severity": "ERROR" if response.status_code >= 500 else "INFO",
        "message": f"{request.method} {request.url.path} {response.status_code}",
        "method": request.method,
        "path": request.url.path,
        "status": response.status_code,
        "latency_ms": round((time.perf_counter() - started) * 1000),
    }
    if user:
        entry |= {"sub": user.sub, "client_id": user.client_id, "actor_chain": user.actor_chain}
    print(json.dumps(entry), flush=True)
    return response
