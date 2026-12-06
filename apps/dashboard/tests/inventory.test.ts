import test from "node:test";
import assert from "node:assert/strict";
import { parseInventory } from "../src/inventory-api.ts";
const empty = {
  state: "UNAVAILABLE",
  reconciliation: "UNVERIFIED",
  execution_eligible: false,
  received_at: null,
  window_start: null,
  window_end: null,
  active_order_count: null,
  history_order_count: null,
  deal_count: null,
  position_count: null,
  unmatched_order_references: null,
};
test("missing history remains unknown and cannot clear reconciliation", () => {
  assert.equal(parseInventory(empty).deal_count, null);
  assert.throws(() => parseInventory({ ...empty, deal_count: 0 }));
  assert.throws(() => parseInventory({ ...empty, reconciliation: "VERIFIED" }));
  assert.throws(() => parseInventory({ ...empty, execution_eligible: true }));
});
test("bounded evidence requires explicit counts and a valid window", () => {
  const fresh = {
    ...empty,
    state: "EVIDENCE_AVAILABLE",
    received_at: "2026-11-09T12:00:01Z",
    window_start: "2026-11-08T12:00:00Z",
    window_end: "2026-11-09T12:00:00Z",
    active_order_count: 0,
    history_order_count: 0,
    deal_count: 0,
    position_count: 0,
    unmatched_order_references: 0,
  };
  assert.equal(parseInventory(fresh).deal_count, 0);
  assert.throws(() => parseInventory({ ...fresh, deal_count: null }));
  assert.throws(() =>
    parseInventory({ ...fresh, unmatched_order_references: 1 }),
  );
  assert.throws(() =>
    parseInventory({ ...fresh, window_start: "2026-11-07T12:00:00Z" }),
  );
});
