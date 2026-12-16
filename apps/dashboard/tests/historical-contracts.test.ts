import test from "node:test";
import assert from "node:assert/strict";
import { parseHistoricalContracts } from "../src/historical-contracts-api.ts";

const valid = {
  status: "STATEMENTS_FILED_NOT_FULL_SPECS",
  statement_count: 1,
  image_count: 1,
  files: [
    {
      name: "october.pdf",
      kind: "statement",
      covers_october_month: true,
      covers_november_holdout: false,
      eurusd_closed_trades: 0,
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
  historical_applicability: "UNVERIFIED",
  historical_specs_confirmed: false,
};

test("historical contracts cannot parse P&L or confirmed specs", () => {
  assert.equal(
    parseHistoricalContracts(valid).historical_specs_confirmed,
    false,
  );
  assert.throws(() =>
    parseHistoricalContracts({ ...valid, live_unlocked: true }),
  );
  assert.throws(() =>
    parseHistoricalContracts({ ...valid, historical_specs_confirmed: true }),
  );
  assert.throws(() =>
    parseHistoricalContracts({
      ...valid,
      files: [{ ...valid.files[0], profit: "-45.57" }],
    }),
  );
});
