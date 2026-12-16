import test from "node:test";
import assert from "node:assert/strict";
import { parseVendorImports } from "../src/vendor-imports-api.ts";

const valid = {
  status: "VENDOR_IMPORT_NOT_ACCEPTED",
  file_count: 1,
  files: [
    {
      name: "vibe-trading-november-holdout-import.json",
      status: "VENDOR_IMPORT_NOT_ACCEPTED",
      evidence_count: 1,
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

test("vendor imports cannot parse P&L content or live unlock", () => {
  assert.equal(parseVendorImports(valid).actual_fills_verified, false);
  assert.throws(() => parseVendorImports({ ...valid, live_unlocked: true }));
  assert.throws(() =>
    parseVendorImports({ ...valid, actual_fills_verified: true }),
  );
  assert.throws(() =>
    parseVendorImports({
      ...valid,
      files: [{ ...valid.files[0], content: "net P&L USD -151" }],
    }),
  );
});
