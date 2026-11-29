# comolechuga api

Lettuce prices and orders API of the comolechuga proof of concept, served at
`https://api.comolechuga.cl`. It is the existing backend API that both the web
frontend and the MCP server reuse. The contract is section 8 of
[`platform/docs/contracts.md`](https://github.com/comolechuga/platform/blob/main/docs/contracts.md).

| Route | Auth | Purpose |
|---|---|---|
| `GET /healthz` | public | Health check |
| `GET /v1/cities`, `GET /v1/prices?city=` | public (prices: optional token) | Search lettuce prices by city |
| `GET /v1/orders`, `GET /v1/orders/{order_id}` | `orders:read` | View the caller's orders |
| `POST /v1/orders` | `orders:write` | Create an order |
| `GET /docs`, `GET /redoc`, `GET /openapi.json` | public | Generated documentation. `/docs` can sign in and call the API |

## How it works

A FastAPI application that follows the FastAPI documentation's defaults, so
anyone who knows those docs can read it:

```
app/
  main.py           # the FastAPI app, CORS, request log, docs UIs
  static/           # self-hosted Swagger UI and ReDoc (pinned versions)
  config.py         # settings from environment variables (pydantic-settings)
  auth.py           # token verification: Security(get_current_user, scopes=[...])
  models.py         # Pydantic request and response models
  prices.py         # mock prices and city resolution
  orders.py         # order pricing, lifecycle and stores (Firestore, memory)
  routers/
    prices.py       # /v1/cities, /v1/prices
    orders.py       # /v1/orders
```

- **Authentication.** Tokens are verified in the API itself with PyJWT:
  RS256 against the Auth0 JWKS, issuer, audience `https://api.comolechuga.cl`
  and expiry. Then the route's scopes are checked, declared with
  `Security(get_current_user, scopes=[...])`.
  - A missing or invalid token gets `401` with `WWW-Authenticate: Bearer`.
  - A missing scope gets `403` with
    `WWW-Authenticate: Bearer error="insufficient_scope", scope="..."`. The
    FastAPI tutorial uses 401 here, but RFC 6750 reserves 401 for a missing
    or invalid token, and this is the only deliberate deviation from the
    tutorial.
  - `GET /v1/cities` never looks at the token. `GET /v1/prices` is public,
    but when a token is sent it must be valid (otherwise `401`), and the
    request log records who searched. The MCP server sends one, so searches
    from ChatGPT are attributed to the user.
- **Try it from `/docs`.** "Authorize" signs in with Auth0 (Google or email)
  through the authorization code flow with PKCE, as the public client
  `comolechuga-api-docs`, and gets a token for this API with the selected
  scopes. "Try it out" then calls the real API as that user, and the orders
  show up on the website as **Documentación de la API**.
  - Swagger UI and ReDoc are served from `app/static/`, not from a CDN,
    because the page holds the user's token ("Custom Docs UI Static Assets"
    in the FastAPI docs). `app/static/README.md` records the versions.
  - The client has no secret and no refresh tokens, so a session lasts one
    access token (15 minutes).
- **Errors** are FastAPI's defaults: `{"detail": "..."}`, and `422` with
  Pydantic's error list for invalid input.
- **Ownership.** The user is the token's `sub`. Orders live in Firestore at
  `users/{sub}/orders/{id}`, so a user can only ever read their own orders
  (another user's order id returns `404`).
- **Channel.** Each order records `created_by.client_id` (token `client_id`,
  or `azp`) and `created_by.actor` (the innermost `act.sub` of an
  On-Behalf-Of chain, e.g. ChatGPT behind the MCP).
- **Request log.** Every request writes one JSON log line with method, path,
  status, `sub`, `client_id` and the `act` chain, so you can see which channel
  acted (web, MCP, ChatGPT). Tokens are never logged. Uvicorn also writes its
  plain-text access log.
- **Mock data.** Prices, cities and the order lifecycle (pending → shipped
  after 5 min → delivered after 30 min) are deterministic mocks.
  `tests/reference_prices.json` pins every price.

## Local development

Requires [uv](https://docs.astral.sh/uv/).

```sh
uv sync
docker compose up --build   # API on http://localhost:8081, Firestore emulator on :8085
```

The compose `api` service runs `fastapi dev` with `app/` mounted, against the
Firestore emulator, and verifies real Auth0 tokens for
`https://api.comolechuga.cl`. Open http://localhost:8081/docs.

## Tests

```sh
uv run pytest                     # unit and HTTP tests (TestClient, fake JWKS)
docker compose up -d firestore
FIRESTORE_EMULATOR_HOST=127.0.0.1:8085 uv run pytest   # also the Firestore test
```

The HTTP tests replace the JWKS client and the order store with
`app.dependency_overrides`. CI runs every test except the Firestore one.

## Deployment

Every push to `main` runs `.github/workflows/deploy.yml`:
1. lint and tests;
2. build and push `us-central1-docker.pkg.dev/lettuce-mcp/services/api:<sha>`;
3. `terraform apply` in `infra/` with the image digest.

CI authenticates through Workload Identity Federation as `ci-api`.

`infra/` manages:

- the Firestore database (`api-<random suffix>`, no delete protection);
- the Cloud Run service `api` (internal load balancer ingress only,
  `allUsers` invoker, runtime SA `run-api`, 1 to 2 instances (one always warm, CPU only during requests));
- the Auth0 resource server `https://api.comolechuga.cl` with scopes
  `orders:read` and `orders:write`. Clients get access through grants in
  their own repositories (`web`, `mcp`);
- the Auth0 client `comolechuga-api-docs` of the Swagger UI, its login
  connections and its grant to the API. It lives here because this
  repository serves `/docs`.

Never apply locally. A local plan:

```sh
cd infra
terraform init
terraform plan -var auth0_cli_login=true -var image=<repository>@sha256:<digest>
```
