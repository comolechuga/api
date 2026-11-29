import assert from "node:assert/strict";
import { test } from "node:test";
import { quote, resolveCity, unitPrice, VARIETIES } from "../src/prices.js";

test("resolveCity ignores case, accents and extra spaces", () => {
  assert.equal(resolveCity("valparaiso"), "Valparaíso");
  assert.equal(resolveCity("  VIÑA   DEL mar "), "Viña del Mar");
  assert.equal(resolveCity("Gotham"), undefined);
});

test("prices are deterministic and rounded to 10 CLP", () => {
  for (const variety of VARIETIES) {
    const price = unitPrice("Santiago", variety);
    assert.equal(price, unitPrice("santiago", variety));
    assert.equal(price % 10, 0);
    assert.ok(price > 0);
  }
});

test("quote lists every variety", () => {
  const result = quote("Temuco");
  assert.equal(result.currency, "CLP");
  assert.deepEqual(
    result.prices.map((p) => p.variety),
    [...VARIETIES],
  );
});
