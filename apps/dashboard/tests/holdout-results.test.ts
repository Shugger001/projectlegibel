import test from "node:test";
import assert from "node:assert/strict";
import { parseHoldoutResults } from "../src/holdout-results-api.ts";

const valid = {
  status: "CONDITIONAL_HOLDOUT_NOT_ACCEPTED",
  file_count: 1,
  files: [
    {
      name: "november-2026-m5-holdout-result.json",
      status: "CONDITIONAL_HOLDOUT_NOT_ACCEPTED",
      session_count: 3,
      scenario_count: 3,
      source_tick_count: 10,
      actual_fills_verified: false,
      backtest_eligible: false,
      execution_eligible: false,
    },
  ],
  import: "NOT_ATTEMPTED",
  research_import_eligible: false,
  backtest_eligible: false,
  execution_eligible: false,
  live_unlocked: false,
  empirical_acceptance: false,
  dispatch: "NOT_ATTEMPTED",
  actual_fills_verified: false,
};

test("holdout results cannot parse trade lists or live unlock", () => {
  assert.equal(parseHoldoutResults(valid).actual_fills_verified, false);
  assert.throws(() => parseHoldoutResults({ ...valid, live_unlocked: true }));
  assert.throws(() =>
    parseHoldoutResults({ ...valid, actual_fills_verified: true }),
  );
  assert.throws(() =>
    parseHoldoutResults({
      ...valid,
      files: [{ ...valid.files[0], scenarios: [{ net_pnl_usd: "-151" }] }],
    }),
  );
});
