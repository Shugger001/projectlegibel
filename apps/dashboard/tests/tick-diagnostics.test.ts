import test from "node:test";
import assert from "node:assert/strict";
import { parseTickDiagnostics } from "../src/tick-diagnostics-api.ts";

const valid = {
  status: "DIAGNOSTICS_ONLY_REVIEW_REQUIRED",
  file_count: 1,
  files: [
    {
      name: "EURUSD-2026-10.raw.diagnostics.json",
      status: "DIAGNOSTICS_ONLY_REVIEW_REQUIRED",
      symbol: "EURUSD",
      rows: 3,
      conflicting_timestamp_groups: 1,
      session_schedule: "UNVERIFIED",
      research_import_eligible: false,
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
  session_schedule: "UNVERIFIED",
};

test("tick diagnostics cannot parse import, sessions, or live unlock", () => {
  assert.equal(parseTickDiagnostics(valid).import, "NOT_ATTEMPTED");
  assert.throws(() => parseTickDiagnostics({ ...valid, import: "IMPORTED" }));
  assert.throws(() =>
    parseTickDiagnostics({ ...valid, backtest_eligible: true }),
  );
  assert.throws(() =>
    parseTickDiagnostics({ ...valid, session_schedule: "COMPLETE" }),
  );
  assert.throws(() => parseTickDiagnostics({ ...valid, live_unlocked: true }));
  assert.throws(() =>
    parseTickDiagnostics({
      ...valid,
      files: [{ ...valid.files[0], execution_eligible: true }],
    }),
  );
});
