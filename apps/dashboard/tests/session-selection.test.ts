import test from "node:test";
import assert from "node:assert/strict";
import { parseSessionSelection } from "../src/session-selection-api.ts";

const valid = {
  status: "SESSION_SELECTION_STORED",
  file_count: 1,
  files: [
    {
      name: "october-2026-m5-session-selection.json",
      status: "SESSION_SELECTION_STORED",
      session_count: 14,
      jointly_complete_sessions: 6,
      incomplete_sessions: 8,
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

test("session selection cannot parse session lists or live unlock", () => {
  assert.equal(parseSessionSelection(valid).backtest_eligible, false);
  assert.throws(() => parseSessionSelection({ ...valid, live_unlocked: true }));
  assert.throws(() =>
    parseSessionSelection({ ...valid, backtest_eligible: true }),
  );
  assert.throws(() =>
    parseSessionSelection({
      ...valid,
      files: [{ ...valid.files[0], sessions: [] }],
    }),
  );
});
