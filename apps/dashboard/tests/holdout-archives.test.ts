import test from "node:test";
import assert from "node:assert/strict";
import { parseHoldoutArchives } from "../src/holdout-archives-api.ts";

const valid = {
  status: "HOLDOUT_ARCHIVES_SKIPPED",
  completeness: "OPERATOR_SKIPPED",
  symbol: "EURUSD",
  required_count: 6,
  missing_count: 6,
  skipped: true,
  skip_reason: "Operator skipped",
  session_schedule: "UNVERIFIED",
  research_import_eligible: false,
  backtest_eligible: false,
  execution_eligible: false,
  empirical_acceptance: false,
  live_unlocked: false,
  dispatch: "NOT_ATTEMPTED",
};

test("holdout archives cannot parse acceptance or live unlock", () => {
  assert.equal(parseHoldoutArchives(valid).completeness, "OPERATOR_SKIPPED");
  assert.throws(() =>
    parseHoldoutArchives({ ...valid, empirical_acceptance: true }),
  );
  assert.throws(() =>
    parseHoldoutArchives({ ...valid, backtest_eligible: true }),
  );
  assert.throws(() => parseHoldoutArchives({ ...valid, live_unlocked: true }));
  assert.throws(() =>
    parseHoldoutArchives({ ...valid, session_schedule: "VERIFIED" }),
  );
});
