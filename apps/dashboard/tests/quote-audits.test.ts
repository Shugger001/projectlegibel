import test from "node:test";
import assert from "node:assert/strict";
import { parseQuoteAudits } from "../src/quote-audits-api.ts";

const valid = {
  status: "CONDITIONAL_QUOTE_AUDITS",
  file_count: 1,
  files: [
    {
      name: "october-2026-m5-entry-quote-audit.json",
      status: "CONDITIONAL_ENTRY_QUOTE_AUDIT",
      kind: "CONDITIONAL_ENTRY_QUOTE_AUDIT",
      count_total: 142,
      actual_orders: 0,
      actual_fills_verified: false,
      reconciliation: "UNVERIFIED",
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
  reconciliation: "UNVERIFIED",
  actual_fills_verified: false,
};

test("quote audits cannot parse verified fills or result lists", () => {
  assert.equal(parseQuoteAudits(valid).actual_fills_verified, false);
  assert.throws(() => parseQuoteAudits({ ...valid, live_unlocked: true }));
  assert.throws(() =>
    parseQuoteAudits({ ...valid, actual_fills_verified: true }),
  );
  assert.throws(() =>
    parseQuoteAudits({ ...valid, reconciliation: "VERIFIED" }),
  );
  assert.throws(() =>
    parseQuoteAudits({
      ...valid,
      files: [{ ...valid.files[0], findings: [] }],
    }),
  );
});
