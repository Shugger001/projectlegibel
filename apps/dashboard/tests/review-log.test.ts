import test from "node:test";
import assert from "node:assert/strict";
import { parseReviewHistory } from "../src/review-log-api.ts";
const empty = {
  state: "NOT_STARTED",
  checked_at: "2026-11-09T12:00:00Z",
  total: null,
  archive_required: false,
  execution_eligible: false,
  reconciliation: "UNVERIFIED",
  records: [],
};
test("unavailable review history cannot masquerade as verified or empty", () => {
  assert.equal(parseReviewHistory(empty).total, null);
  assert.throws(() => parseReviewHistory({ ...empty, total: 0 }));
  assert.throws(() =>
    parseReviewHistory({ ...empty, execution_eligible: true }),
  );
  assert.throws(() =>
    parseReviewHistory({ ...empty, reconciliation: "VERIFIED" }),
  );
});
test("historical reviews require ordered records and explicit unknown values", () => {
  const fresh = {
    ...empty,
    state: "VERIFIED_LOG",
    total: 1,
    records: [
      {
        sequence: 1,
        recorded_at: "2026-11-09T11:59:59Z",
        state: "NO_ACTIVITY_MATCH",
        reviewed_deals: 0,
        difference: "0.00",
        currency: "USD",
      },
    ],
  };
  assert.equal(parseReviewHistory(fresh).records[0].reviewed_deals, 0);
  assert.throws(() =>
    parseReviewHistory({
      ...fresh,
      records: [{ ...fresh.records[0], sequence: 2 }],
    }),
  );
  assert.throws(() =>
    parseReviewHistory({
      ...fresh,
      records: [{ ...fresh.records[0], reviewed_deals: null }],
    }),
  );
  assert.throws(() =>
    parseReviewHistory({
      ...fresh,
      records: [{ ...fresh.records[0], state: "LIVE_ENABLED" }],
    }),
  );
});
