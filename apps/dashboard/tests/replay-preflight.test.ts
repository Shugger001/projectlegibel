import test from "node:test";
import assert from "node:assert/strict";
import { parseReplayPreflight } from "../src/replay-preflight-api.ts";

const valid = {
  status: "PREFLIGHT_REVIEW_REQUIRED",
  file_count: 1,
  files: [
    {
      name: "october-2026-m5-replay-preflight.json",
      status: "PREFLIGHT_REVIEW_REQUIRED",
      symbol_count: 2,
      session_count: 6,
      candles_missing_availability: 3456,
      candles_with_off_grid_prices: 1383,
      availability: "UNVERIFIED",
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
  availability: "UNVERIFIED",
};

test("replay preflight cannot parse availability or live unlock", () => {
  assert.equal(parseReplayPreflight(valid).availability, "UNVERIFIED");
  assert.throws(() => parseReplayPreflight({ ...valid, live_unlocked: true }));
  assert.throws(() =>
    parseReplayPreflight({ ...valid, availability: "CURRENT" }),
  );
  assert.throws(() =>
    parseReplayPreflight({ ...valid, backtest_eligible: true }),
  );
});
