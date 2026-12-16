import test from "node:test";
import assert from "node:assert/strict";
import { parseEvidenceNeeded } from "../src/evidence-needed-api.ts";

const valid = {
  status: "HISTORICAL_EVIDENCE_REQUIRED",
  file_count: 1,
  files: [
    {
      name: "october-2026.evidence-needed.json",
      status: "HISTORICAL_EVIDENCE_REQUIRED",
      symbol_count: 2,
      missing_count: 12,
      current_pages_are_historical_proof: false,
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

test("evidence-needed cannot parse help pages as proof or live unlock", () => {
  assert.equal(parseEvidenceNeeded(valid).empirical_acceptance, false);
  assert.throws(() => parseEvidenceNeeded({ ...valid, live_unlocked: true }));
  assert.throws(() =>
    parseEvidenceNeeded({ ...valid, backtest_eligible: true }),
  );
  assert.throws(() =>
    parseEvidenceNeeded({ ...valid, empirical_acceptance: true }),
  );
  assert.throws(() =>
    parseEvidenceNeeded({
      ...valid,
      files: [{ ...valid.files[0], current_pages_are_historical_proof: true }],
    }),
  );
});
