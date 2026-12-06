import test from "node:test";
import assert from "node:assert/strict";
import { baselineMessage, parseBaseline } from "../src/baseline-api.ts";
const empty = {
  state: "BASELINE_MISSING",
  baseline_at: null,
  currency: null,
  starting_balance: null,
  cashflow: null,
  checked_at: "2026-11-09T12:00:00Z",
  valid_until: null,
  reconciliation: "UNVERIFIED",
  execution_eligible: false,
};
test("a starting baseline never certifies reconciliation or permits execution", () => {
  assert.equal(parseBaseline(empty).state, "BASELINE_MISSING");
  assert.throws(() => parseBaseline({ ...empty, reconciliation: "VERIFIED" }));
  assert.throws(() => parseBaseline({ ...empty, execution_eligible: true }));
  assert.throws(() => parseBaseline({ ...empty, starting_balance: "0" }));
  assert.throws(() => parseBaseline({ ...empty, state: "NO_ACTIVITY_MATCH" }));
});
test("comparison expires while the historical reference remains explicit", () => {
  const current = parseBaseline({
    ...empty,
    state: "NO_ACTIVITY_MATCH",
    baseline_at: "2026-11-09T11:00:00Z",
    currency: "USD",
    starting_balance: "1000.0",
    cashflow: {
      deal_count: 0,
      trade_profit: "0",
      balance_operations: "0",
      commission: "0",
      swap: "0",
      fees: "0",
      expected_balance: "1000.0",
      observed_balance: "1000.0",
      difference: "0",
    },
    valid_until: "2026-11-09T12:00:01Z",
  });
  const now = Date.parse(empty.checked_at);
  assert.match(baselineMessage(current, now), /No new activity observed/);
  assert.match(baselineMessage(current, now + 1001), /unavailable/);
  assert.equal(current.starting_balance, "1000.0");
  assert.throws(() => parseBaseline({ ...current, starting_balance: 1000 }));
  assert.throws(() =>
    parseBaseline({ ...current, valid_until: "2026-11-09T12:00:03Z" }),
  );
});

test("cashflow arithmetic must agree exactly before displaying a match", () => {
  const sample = {
    ...empty,
    state: "CASHFLOW_MATCH",
    baseline_at: "2026-11-09T11:00:00Z",
    currency: "USD",
    starting_balance: "1000.0",
    valid_until: "2026-11-09T12:00:01Z",
    cashflow: {
      deal_count: 2,
      trade_profit: "10",
      balance_operations: "0",
      commission: "-0.2",
      swap: "-0.1",
      fees: "-0.02",
      expected_balance: "1009.68",
      observed_balance: "1009.68",
      difference: "0.00",
    },
  };
  assert.equal(parseBaseline(sample).cashflow?.expected_balance, "1009.68");
  assert.throws(() =>
    parseBaseline({
      ...sample,
      cashflow: { ...sample.cashflow, difference: "0.01" },
    }),
  );
  assert.throws(() =>
    parseBaseline({
      ...sample,
      cashflow: { ...sample.cashflow, observed_balance: "1009.69" },
    }),
  );
  assert.throws(() =>
    parseBaseline({ ...sample, state: "UNSUPPORTED_DEAL_REQUIRES_REVIEW" }),
  );
});

test("archive coverage cannot skip the baseline or claim future coverage", () => {
  const base = {
    ...empty,
    state: "AWAITING_ALIGNED_EVIDENCE",
    baseline_at: "2026-11-09T11:00:00Z",
    currency: "USD",
    starting_balance: "1000.0",
    valid_until: "2026-11-09T12:00:01Z",
    coverage: {
      state: "CONTIGUOUS_ARCHIVE",
      from: "2026-11-09T11:00:00Z",
      through: "2026-11-09T12:00:00Z",
      archived_windows: 3,
      archive_head: "0".repeat(64),
    },
  };
  assert.equal(parseBaseline(base).coverage?.archived_windows, 3);
  assert.throws(() =>
    parseBaseline({
      ...base,
      coverage: { ...base.coverage, from: "2026-11-09T11:01:00Z" },
    }),
  );
  assert.throws(() =>
    parseBaseline({
      ...base,
      coverage: { ...base.coverage, through: "2026-11-09T13:00:00Z" },
    }),
  );
});
