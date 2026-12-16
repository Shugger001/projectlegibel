import test from "node:test";
import assert from "node:assert/strict";
import { parseConditionalReplays } from "../src/conditional-replays-api.ts";

const valid = {
  status: "CONDITIONAL_TECHNICAL_REPLAY_NOT_ACCEPTED",
  file_count: 1,
  files: [
    {
      name: "october-2026-m5-conditional-replay.json",
      status: "CONDITIONAL_TECHNICAL_REPLAY_NOT_ACCEPTED",
      symbol: "EURUSD",
      executed_orders: 0,
      candidate_count: 2,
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

test("conditional replays cannot parse session lists or live unlock", () => {
  assert.equal(parseConditionalReplays(valid).actual_fills_verified, false);
  assert.throws(() =>
    parseConditionalReplays({ ...valid, live_unlocked: true }),
  );
  assert.throws(() =>
    parseConditionalReplays({ ...valid, actual_fills_verified: true }),
  );
  assert.throws(() =>
    parseConditionalReplays({
      ...valid,
      files: [{ ...valid.files[0], sessions: [{ decisions: [] }] }],
    }),
  );
});
