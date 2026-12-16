import test from "node:test";
import assert from "node:assert/strict";
import { parseHoldoutProtocols } from "../src/holdout-protocols-api.ts";

const valid = {
  status: "HOLDOUT_PROTOCOLS_FROZEN",
  file_count: 1,
  files: [
    {
      name: "november-2026-week2-m5-holdout-protocol.json",
      status: "AWAITING_SOURCE_TICKS",
      symbol: "EURUSD",
      timeframe: "M5",
      holdout_status: "AWAITING_SOURCE_TICKS",
      actual_fill_status: "NOT_RECORDED",
      required_archive_count: 6,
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
};

test("holdout protocols cannot parse result trades or live unlock", () => {
  assert.equal(parseHoldoutProtocols(valid).empirical_acceptance, false);
  assert.throws(() => parseHoldoutProtocols({ ...valid, live_unlocked: true }));
  assert.throws(() =>
    parseHoldoutProtocols({ ...valid, empirical_acceptance: true }),
  );
  assert.throws(() =>
    parseHoldoutProtocols({
      ...valid,
      files: [{ ...valid.files[0], scenarios: [] }],
    }),
  );
  assert.throws(() =>
    parseHoldoutProtocols({
      ...valid,
      files: [{ ...valid.files[0], execution_eligible: true }],
    }),
  );
});
