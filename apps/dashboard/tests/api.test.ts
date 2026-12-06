import test from "node:test";
import assert from "node:assert/strict";
import { parseHealth, parsePage, parseView, display } from "../src/api.ts";

const health = {
  status: "ready",
  database: "connected",
  mode: "LIVE_LOCKED",
  checked_at: "2026-11-03T00:00:00Z",
  bridge: "unavailable",
  calendar: "unavailable",
  restrictions: ["EXECUTION_NOT_IMPLEMENTED"],
  trading_eligible: false,
};
test("a server response cannot enable execution in the dashboard", () => {
  assert.equal(parseHealth(health).trading_eligible, false);
  assert.throws(() => parseHealth({ ...health, trading_eligible: true }));
  assert.throws(() =>
    parseView({
      view: "overview",
      checked_at: health.checked_at,
      collections: {},
      configuration: {},
      trading_eligible: true,
    }),
  );
});
test("unavailable financial values never become zero", () => {
  assert.equal(display(null, "balance"), "Unavailable");
  assert.equal(display(undefined, "balance"), "Unavailable");
  assert.equal(display("0.0000000000", "balance"), "0.0000000000");
});
test("decimal price precision survives display", () => {
  assert.equal(display("123.1234567890", "balance"), "123.1234567890");
});
test("a data error cannot parse as a successful empty collection", () => {
  assert.throws(() => parsePage({ detail: "Database unavailable" }));
  assert.throws(() => parsePage({ records: [], total: -1, next_before: null }));
  assert.deepEqual(parsePage({ records: [], total: 0, next_before: null }), {
    records: [],
    total: 0,
    next_before: null,
  });
});
test("malformed configuration values fail validation", () => {
  assert.throws(() =>
    parseView({
      view: "settings",
      checked_at: health.checked_at,
      collections: {},
      configuration: { database_url: 123 },
      trading_eligible: false,
    }),
  );
});
