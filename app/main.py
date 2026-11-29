import json
import time

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from .config import get_settings
from .routers import orders, prices

app = FastAPI(
    title="comolechuga API",
    summary="Lettuce prices (public) and the caller's orders (Auth0 scopes).",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origins,
    allow_methods=["GET", "POST"],
    allow_headers=["authorization", "content-type"],
    expose_headers=["www-authenticate"],
)

app.include_router(prices.router)
app.include_router(orders.router)


@app.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok"}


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
