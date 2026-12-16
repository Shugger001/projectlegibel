import test from "node:test";
import assert from "node:assert/strict";
import { parseBrokerExports } from "../src/broker-exports-api.ts";

const valid = {
  status: "AUTHENTICATED_RAW_EXPORT_REVIEWED",
  file_count: 1,
  files: [
    {
      name: "history.zip",
      status: "AUTHENTICATED_RAW_EXPORT_REVIEWED",
      symbol_count: 1,
      rows: 2,
      data_rights: "UNVERIFIED",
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
  data_rights: "UNVERIFIED",
};

test("broker exports cannot parse import, backtest, or live unlock", () => {
  assert.equal(parseBrokerExports(valid).import, "NOT_ATTEMPTED");
  assert.throws(() => parseBrokerExports({ ...valid, import: "IMPORTED" }));
  assert.throws(() =>
    parseBrokerExports({ ...valid, backtest_eligible: true }),
  );
  assert.throws(() => parseBrokerExports({ ...valid, live_unlocked: true }));
  assert.throws(() =>
    parseBrokerExports({ ...valid, data_rights: "LICENSED" }),
  );
  assert.throws(() =>
    parseBrokerExports({
      ...valid,
      files: [{ ...valid.files[0], execution_eligible: true }],
    }),
  );
});
