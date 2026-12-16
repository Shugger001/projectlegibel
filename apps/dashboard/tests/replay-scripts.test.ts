import test from "node:test";
import assert from "node:assert/strict";
import { parseReplayScripts } from "../src/replay-scripts-api.ts";

const valid = {
  status: "SOURCE_SCRIPT_NOT_EXECUTED",
  file_count: 1,
  files: [
    {
      name: "november-2026-week2-replay.py",
      status: "SOURCE_SCRIPT_NOT_EXECUTED",
      byte_count: 100,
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

test("replay scripts cannot parse source or live unlock", () => {
  assert.equal(parseReplayScripts(valid).execution_eligible, false);
  assert.throws(() => parseReplayScripts({ ...valid, live_unlocked: true }));
  assert.throws(() =>
    parseReplayScripts({ ...valid, execution_eligible: true }),
  );
  assert.throws(() =>
    parseReplayScripts({
      ...valid,
      files: [{ ...valid.files[0], source: "print(1)" }],
    }),
  );
});
