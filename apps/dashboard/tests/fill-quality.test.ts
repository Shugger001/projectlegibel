import test from "node:test";
import assert from "node:assert/strict";
import { parseFillQuality } from "../src/fill-quality-api.ts";

const valid = {
  status: "STORED_DEMO_REVIEW",
  quality_status: "QUALITY_INCOMPLETE",
  fill_count: 4,
  lineage: "ROUND_TRIP_MATCHED",
  inventory: "UNAVAILABLE",
  reason_codes: ["STANDALONE_EXPORT_UNBOUND"],
  reconciliation: "UNVERIFIED",
  execution_eligible: false,
  live_unlocked: false,
  dispatch: "NOT_ATTEMPTED",
};

test("fill quality cannot parse verified reconciliation or live unlock", () => {
  assert.equal(parseFillQuality(valid).reconciliation, "UNVERIFIED");
  assert.throws(() =>
    parseFillQuality({ ...valid, reconciliation: "VERIFIED" }),
  );
  assert.throws(() => parseFillQuality({ ...valid, live_unlocked: true }));
  assert.throws(() =>
    parseFillQuality({ ...valid, execution_eligible: true }),
  );
  assert.throws(() => parseFillQuality({ ...valid, dispatch: "DISPATCHED" }));
});
