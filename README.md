# comolechuga api

Lettuce prices and orders API of the comolechuga proof of concept, served at
`https://api.comolechuga.cl`. In the airline analogy this is the existing
backend API (search flights, view and create bookings) that both the web
frontend and the MCP server reuse. The contract is section 8 of
[`platform/docs/contracts.md`](https://github.com/comolechuga/platform/blob/main/docs/contracts.md).

| Route | Auth | Airline equivalent |
|---|---|---|
| `GET /healthz` | public | |
| `GET /v1/cities`, `GET /v1/prices?city=` | public | Search flights |
| `GET /v1/orders`, `GET /v1/orders/{id}` | `orders:read` | View my bookings |
| `POST /v1/orders` | `orders:write` | Book a flight |
| `GET /openapi.json` | public | OpenAPI 3.1 description |

## How it works

- Express 5 + TypeScript (`src/`). Tokens are verified in the API itself with
  `jose`: RS256 against the Auth0 JWKS, issuer, audience
  `https://api.comolechuga.cl`, expiry, then the route's scope. Missing or
  invalid tokens get `401` and scope failures `403`, both with
  `WWW-Authenticate`. Public routes never look at the token.
- The user is the token's `sub`. Orders live in Firestore at
  `users/{sub}/orders/{id}`, so a user can only ever read their own orders
  (another user's order id returns `404`).
- Each order records `createdBy.clientId` (token `client_id`, or `azp`) and
  `createdBy.actor` (the innermost `act.sub` of an On-Behalf-Of chain, e.g.
  ChatGPT behind the MCP).
- Every request writes one JSON log line with method, path, status, `sub`,
  `client_id` and the `act` chain, so you can see which channel acted
  (web, MCP, ChatGPT). Tokens are never logged.
- Prices, cities and the order lifecycle (pending → shipped after 5 min →
  delivered after 30 min) are deterministic mocks copied from the archived
  `public-chatgpt-app` server.

## Local development

```sh
npm install
docker compose up --build   # API on http://localhost:8081, Firestore emulator on :8085
```

The compose `api` service runs `tsx watch` with `src/` mounted, against the
Firestore emulator, and verifies real Auth0 tokens for `https://api.comolechuga.cl`.

## Tests

```sh
npm run typecheck
npm test                                  # unit + HTTP tests with a local JWKS
docker compose up -d firestore
FIRESTORE_EMULATOR_HOST=127.0.0.1:8085 npm test   # also runs the Firestore integration test
```

CI runs the unit and HTTP tests; the Firestore integration test is skipped there.

## Deployment

Every push to `main` runs `.github/workflows/deploy.yml`: tests, then build
and push `us-central1-docker.pkg.dev/lettuce-mcp/services/api:<sha>`, then
`terraform apply` in `infra/` with the image digest. CI authenticates through
Workload Identity Federation as `ci-api`.

`infra/` manages:

- the Firestore database (`api-<random suffix>`, no delete protection);
- the Cloud Run service `api` (internal load balancer ingress only,
  `allUsers` invoker, runtime SA `run-api`, 0 to 2 instances);
- the Auth0 resource server `https://api.comolechuga.cl` with scopes
  `orders:read` and `orders:write`. Clients get access through grants in
  their own repositories (`web`, `mcp`).

Never apply locally. A local plan:

```sh
cd infra
terraform init
terraform plan -var auth0_cli_login=true -var image=<repository>@sha256:<digest>
```
