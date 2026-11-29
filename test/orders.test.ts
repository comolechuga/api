import assert from "node:assert/strict";
import { randomUUID } from "node:crypto";
import { test } from "node:test";
import {
  buildRecord,
  FirestoreOrderStore,
  MemoryOrderStore,
  SHIPPING_FEE_CLP,
  statusFor,
  toOrder,
} from "../src/orders.js";
import { unitPrice } from "../src/prices.js";

const input = { city: "Santiago", variety: "costina", quantity: 3, address: "Av. Siempre Viva 742" } as const;

test("status advances with age", () => {
  const created = new Date("2026-01-01T00:00:00Z");
  const at = (minutes: number) => new Date(created.getTime() + minutes * 60_000);
  assert.equal(statusFor(created, at(0)), "pending");
  assert.equal(statusFor(created, at(4.9)), "pending");
  assert.equal(statusFor(created, at(5)), "shipped");
  assert.equal(statusFor(created, at(30)), "delivered");
});

test("orders are priced with the city unit price plus shipping", () => {
  const record = buildRecord(input, { clientId: "spa" });
  assert.equal(record.unitPrice, unitPrice("Santiago", "costina"));
  assert.equal(record.total, record.unitPrice * 3 + SHIPPING_FEE_CLP);
  const order = toOrder("abc", record);
  assert.equal(order.currency, "CLP");
  assert.deepEqual(order.createdBy, { clientId: "spa" });
});

test("memory store lists newest first and filters by status", async () => {
  let now = new Date("2026-01-01T00:00:00Z");
  const store = new MemoryOrderStore(() => now);
  const old = await store.create("alice", input, { clientId: "spa" });
  now = new Date(now.getTime() + 10 * 60_000);
  const recent = await store.create("alice", input, { clientId: "mcp", actor: "chatgpt" });

  assert.deepEqual((await store.list("alice")).map((o) => o.id), [recent.id, old.id]);
  assert.deepEqual((await store.list("alice", "shipped")).map((o) => o.id), [old.id]);
  assert.deepEqual((await store.list("bob")), []);
  assert.equal(await store.get("bob", old.id), undefined);
  assert.equal((await store.get("alice", recent.id))?.createdBy.actor, "chatgpt");
});

// Integration test: needs the Firestore emulator, e.g. `docker compose up -d firestore`
// and FIRESTORE_EMULATOR_HOST=127.0.0.1:8085.
const skip = process.env.FIRESTORE_EMULATOR_HOST ? false : "FIRESTORE_EMULATOR_HOST is not set";

test("firestore store keeps orders per user, newest first", { skip }, async () => {
  process.env.GOOGLE_CLOUD_PROJECT ??= "lettuce-mcp";
  const store = new FirestoreOrderStore(`test-${randomUUID().slice(0, 8)}`);
  const alice = `auth0|alice-${randomUUID()}`;
  const bob = `auth0|bob-${randomUUID()}`;

  const first = await store.create(alice, input, { clientId: "spa" });
  const second = await store.create(alice, { ...input, city: "Temuco" }, { clientId: "mcp-obo", actor: "chatgpt" });
  const bobs = await store.create(bob, { ...input, city: "Arica" }, { clientId: "spa" });

  assert.equal(first.status, "pending");
  assert.equal(first.total, unitPrice("Santiago", "costina") * 3 + SHIPPING_FEE_CLP);
  assert.deepEqual((await store.list(alice)).map((o) => o.id), [second.id, first.id]);
  assert.equal((await store.list(alice, "delivered")).length, 0);
  assert.equal((await store.list(bob)).length, 1);

  const fetched = await store.get(alice, second.id);
  assert.deepEqual(fetched?.createdBy, { clientId: "mcp-obo", actor: "chatgpt" });
  assert.deepEqual((await store.get(alice, first.id))?.createdBy, { clientId: "spa" });
  assert.equal(await store.get(alice, bobs.id), undefined, "another user's order is not visible");
  assert.equal(await store.get(alice, "../x"), undefined);
});
