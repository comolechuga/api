import assert from "node:assert/strict";
import { createServer, type Server } from "node:http";
import type { AddressInfo } from "node:net";
import { after, before, test } from "node:test";
import { exportJWK, generateKeyPair, SignJWT, type CryptoKey } from "jose";
import { createApp } from "../src/app.js";
import { TokenVerifier } from "../src/auth.js";
import type { Config } from "../src/config.js";
import { MemoryOrderStore } from "../src/orders.js";

const audience = "https://api.comolechuga.cl";
let jwksServer: Server;
let apiServer: Server;
let privateKey: CryptoKey;
let otherKey: CryptoKey;
let issuer: string;
let base: string;
const logs: string[] = [];
const originalLog = console.log;

before(async () => {
  const keys = await generateKeyPair("RS256");
  privateKey = keys.privateKey;
  otherKey = (await generateKeyPair("RS256")).privateKey;
  const jwk = { ...(await exportJWK(keys.publicKey)), kid: "test-key", alg: "RS256", use: "sig" };
  jwksServer = createServer((req, res) => {
    if (req.url === "/.well-known/jwks.json") {
      res.setHeader("content-type", "application/json");
      res.end(JSON.stringify({ keys: [jwk] }));
    } else {
      res.statusCode = 404;
      res.end();
    }
  });
  await new Promise<void>((resolve) => jwksServer.listen(0, "127.0.0.1", resolve));
  issuer = `http://127.0.0.1:${(jwksServer.address() as AddressInfo).port}/`;

  const config: Config = {
    port: 0,
    issuer,
    audience,
    corsOrigins: ["https://comolechuga.cl", "http://localhost:5173"],
    firestoreDatabaseId: "unused",
  };
  apiServer = createApp(config, new TokenVerifier(config), new MemoryOrderStore()).listen(0, "127.0.0.1");
  await new Promise<void>((resolve) => apiServer.once("listening", resolve));
  base = `http://127.0.0.1:${(apiServer.address() as AddressInfo).port}`;
  console.log = (line: string) => logs.push(line);
});

after(() => {
  console.log = originalLog;
  apiServer.close();
  jwksServer.close();
});

interface TokenOptions {
  sub?: string;
  scope?: string;
  aud?: string;
  iss?: string;
  exp?: string;
  key?: CryptoKey;
  claims?: Record<string, unknown>;
}

function token(options: TokenOptions = {}) {
  return new SignJWT({ scope: options.scope ?? "orders:read orders:write", client_id: "spa-client", ...options.claims })
    .setProtectedHeader({ alg: "RS256", kid: "test-key", typ: "at+jwt" })
    .setIssuer(options.iss ?? issuer)
    .setAudience(options.aud ?? [audience, `${issuer}userinfo`])
    .setSubject(options.sub ?? "auth0|alice")
    .setIssuedAt()
    .setExpirationTime(options.exp ?? "5m")
    .sign(options.key ?? privateKey);
}

function get(path: string, bearer?: string, headers: Record<string, string> = {}) {
  return fetch(`${base}${path}`, {
    headers: { ...(bearer ? { authorization: `Bearer ${bearer}` } : {}), ...headers },
  });
}

function post(path: string, body: unknown, bearer?: string) {
  return fetch(`${base}${path}`, {
    method: "POST",
    headers: { "content-type": "application/json", ...(bearer ? { authorization: `Bearer ${bearer}` } : {}) },
    body: typeof body === "string" ? body : JSON.stringify(body),
  });
}

const validOrder = { city: "santiago", variety: "costina", quantity: 2, address: "Av. Siempre Viva 742" };

// --- Public routes -------------------------------------------------------

test("healthz", async () => {
  const response = await get("/healthz");
  assert.equal(response.status, 200);
  assert.deepEqual(await response.json(), { status: "ok" });
});

test("cities lists the supported cities", async () => {
  const body = await (await get("/v1/cities")).json();
  assert.ok(body.cities.includes("Santiago"));
  assert.ok(body.cities.includes("Valparaíso"));
});

test("prices resolve the city ignoring case, accents and spaces", async () => {
  const response = await get(`/v1/prices?city=${encodeURIComponent("  valparaiso ")}`);
  assert.equal(response.status, 200);
  const body = await response.json();
  assert.equal(body.city, "Valparaíso");
  assert.equal(body.currency, "CLP");
  assert.equal(body.prices.length, 4);
});

test("unknown city is 404 unknown_city listing the cities", async () => {
  const response = await get("/v1/prices?city=Gotham");
  assert.equal(response.status, 404);
  const body = await response.json();
  assert.equal(body.error, "unknown_city");
  assert.match(body.message, /Santiago/);
});

test("public routes ignore tokens, even invalid ones", async () => {
  assert.equal((await get("/v1/prices?city=Santiago", "garbage")).status, 200);
  assert.equal((await get("/v1/cities", await token({ aud: "https://other" }))).status, 200);
});

test("openapi.json describes every route", async () => {
  const doc = await (await get("/openapi.json")).json();
  assert.equal(doc.openapi, "3.1.0");
  assert.deepEqual(Object.keys(doc.paths).sort(), [
    "/healthz",
    "/openapi.json",
    "/v1/cities",
    "/v1/orders",
    "/v1/orders/{id}",
    "/v1/prices",
  ]);
});

test("unknown route is 404 not_found", async () => {
  const response = await get("/nope");
  assert.equal(response.status, 404);
  assert.equal((await response.json()).error, "not_found");
});

// --- 401 / 403 -----------------------------------------------------------

test("no token: 401 without an error parameter", async () => {
  const response = await get("/v1/orders");
  assert.equal(response.status, 401);
  assert.equal(response.headers.get("www-authenticate"), 'Bearer realm="api"');
  assert.equal(response.headers.get("content-type")?.split(";")[0], "application/json");
});

test("invalid tokens: 401 invalid_token", async () => {
  const cases = {
    garbage: "not-a-jwt",
    otherAudience: await token({ aud: "https://mcp.comolechuga.cl/mcp" }),
    otherIssuer: await token({ iss: "https://evil.example/" }),
    expired: await token({ exp: "-1m" }),
    badSignature: await token({ key: otherKey }),
  };
  for (const [name, bearer] of Object.entries(cases)) {
    const response = await get("/v1/orders", bearer);
    assert.equal(response.status, 401, name);
    assert.equal(response.headers.get("www-authenticate"), 'Bearer realm="api", error="invalid_token"', name);
    assert.equal((await response.json()).error, "invalid_token", name);
  }
  const malformed = await get("/v1/orders", undefined, { authorization: "Basic abc" });
  assert.equal(malformed.status, 401);
  assert.match(malformed.headers.get("www-authenticate")!, /invalid_token/);
});

test("HS256 tokens are rejected", async () => {
  const hs = await new SignJWT({ scope: "orders:read" })
    .setProtectedHeader({ alg: "HS256" })
    .setIssuer(issuer)
    .setAudience(audience)
    .setSubject("auth0|alice")
    .setExpirationTime("5m")
    .sign(new TextEncoder().encode("a-shared-secret-of-at-least-32-bytes!"));
  assert.equal((await get("/v1/orders", hs)).status, 401);
});

test("missing scope: 403 insufficient_scope naming the scope", async () => {
  const readOnly = await token({ scope: "orders:read" });
  const response = await post("/v1/orders", validOrder, readOnly);
  assert.equal(response.status, 403);
  assert.equal(response.headers.get("www-authenticate"), 'Bearer error="insufficient_scope", scope="orders:write"');

  const writeOnly = await token({ scope: "orders:write" });
  const list = await get("/v1/orders", writeOnly);
  assert.equal(list.status, 403);
  assert.match(list.headers.get("www-authenticate")!, /scope="orders:read"/);
});

// --- Orders --------------------------------------------------------------

test("create, list and get an order; ownership by sub", async () => {
  const alice = await token({ sub: "auth0|owner-a" });
  const bob = await token({ sub: "auth0|owner-b" });

  const created = await post("/v1/orders", validOrder, alice);
  assert.equal(created.status, 201);
  const { order } = await created.json();
  assert.equal(order.city, "Santiago");
  assert.equal(order.status, "pending");
  assert.equal(order.total, order.unitPrice * 2 + 2990);
  assert.deepEqual(order.createdBy, { clientId: "spa-client" });

  const second = (await (await post("/v1/orders", { ...validOrder, city: "Temuco" }, alice)).json()).order;

  const list = await (await get("/v1/orders", alice)).json();
  assert.deepEqual(list.orders.map((o: { id: string }) => o.id), [second.id, order.id]);
  assert.equal((await (await get("/v1/orders?status=delivered", alice)).json()).orders.length, 0);
  assert.equal((await (await get("/v1/orders?status=pending", alice)).json()).orders.length, 2);

  const fetched = await get(`/v1/orders/${order.id}`, alice);
  assert.equal(fetched.status, 200);
  assert.equal((await fetched.json()).order.id, order.id);

  // User B cannot see user A's orders.
  const foreign = await get(`/v1/orders/${order.id}`, bob);
  assert.equal(foreign.status, 404);
  assert.equal((await foreign.json()).error, "not_found");
  assert.deepEqual((await (await get("/v1/orders", bob)).json()).orders, []);

  assert.equal((await get("/v1/orders/does-not-exist", alice)).status, 404);
});

test("records the client and the innermost actor of a nested act chain", async () => {
  const bearer = await token({
    sub: "auth0|delegated",
    claims: { client_id: undefined, azp: "mcp-obo-client", act: { sub: "mcp-obo-client", act: { sub: "chatgpt-client" } } },
  });
  logs.length = 0;
  const response = await post("/v1/orders", validOrder, bearer);
  assert.equal(response.status, 201);
  assert.deepEqual((await response.json()).order.createdBy, { clientId: "mcp-obo-client", actor: "chatgpt-client" });

  const entry = logs.map((line) => JSON.parse(line)).find((e) => e.method === "POST" && e.path === "/v1/orders");
  assert.ok(entry, "a request log line is written");
  assert.equal(entry.status, 201);
  assert.equal(entry.sub, "auth0|delegated");
  assert.equal(entry.client_id, "mcp-obo-client");
  assert.deepEqual(entry.actor_chain, ["mcp-obo-client", "chatgpt-client"]);
  assert.ok(!logs.some((line) => line.includes(bearer)), "tokens are never logged");
});

test("validation errors are 400 invalid_request", async () => {
  const bearer = await token();
  const invalid = [
    { ...validOrder, quantity: 0 },
    { ...validOrder, quantity: 51 },
    { ...validOrder, quantity: 1.5 },
    { ...validOrder, variety: "iceberg" },
    { ...validOrder, address: "abc" },
    { ...validOrder, address: "x".repeat(201) },
    { ...validOrder, extra: true },
    { city: "Santiago" },
    "{not json",
  ];
  for (const body of invalid) {
    const response = await post("/v1/orders", body, bearer);
    assert.equal(response.status, 400, JSON.stringify(body));
    assert.equal((await response.json()).error, "invalid_request");
  }
  assert.equal((await get("/v1/orders?status=lost", bearer)).status, 400);

  const unknown = await post("/v1/orders", { ...validOrder, city: "Gotham" }, bearer);
  assert.equal(unknown.status, 404);
  assert.equal((await unknown.json()).error, "unknown_city");
});

// --- CORS ----------------------------------------------------------------

test("CORS preflight from the web origin", async () => {
  const response = await fetch(`${base}/v1/orders`, {
    method: "OPTIONS",
    headers: {
      origin: "https://comolechuga.cl",
      "access-control-request-method": "POST",
      "access-control-request-headers": "authorization, content-type",
    },
  });
  assert.equal(response.status, 204);
  assert.equal(response.headers.get("access-control-allow-origin"), "https://comolechuga.cl");
  assert.equal(response.headers.get("access-control-allow-methods"), "GET, POST, OPTIONS");
  assert.equal(response.headers.get("access-control-allow-headers"), "authorization, content-type");
});

test("CORS: other origins get no allow-origin header", async () => {
  const response = await get("/v1/cities", undefined, { origin: "https://evil.example" });
  assert.equal(response.status, 200);
  assert.equal(response.headers.get("access-control-allow-origin"), null);
  const local = await get("/v1/cities", undefined, { origin: "http://localhost:5173" });
  assert.equal(local.headers.get("access-control-allow-origin"), "http://localhost:5173");
});
