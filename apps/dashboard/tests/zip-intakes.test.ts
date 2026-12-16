import test from "node:test";
import assert from "node:assert/strict";
import { parseZipIntakes } from "../src/zip-intakes-api.ts";

const valid = {
  status: "INTAKE_RIGHTS_NOT_RECORDED",
  file_count: 1,
  files: [
    {
      name: "abc.intake.json",
      status: "INTAKE_RIGHTS_NOT_RECORDED",
      archive: "Exness_EURUSD_2026_10.zip",
      rows: 10,
      rights_attestation: "NOT_YET_RECORDED_FOR_THIS_SOURCE",
      availability_basis: "DOWNLOAD_TIME_NOT_CONFIRMED",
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

test("zip intakes cannot parse recorded rights or live unlock", () => {
  assert.equal(parseZipIntakes(valid).research_import_eligible, false);
  assert.throws(() => parseZipIntakes({ ...valid, live_unlocked: true }));
  assert.throws(() =>
    parseZipIntakes({ ...valid, research_import_eligible: true }),
  );
  assert.throws(() =>
    parseZipIntakes({
      ...valid,
      files: [{ ...valid.files[0], rights_attestation: "RECORDED" }],
    }),
  );
});
