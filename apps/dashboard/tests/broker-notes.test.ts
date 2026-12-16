import test from "node:test";
import assert from "node:assert/strict";
import { parseBrokerNotes } from "../src/broker-notes-api.ts";

const valid = {
  status: "CURRENT_NOTES_NOT_HISTORICAL",
  file_count: 1,
  files: [
    {
      name: "current-reference/reference.json",
      status: "CURRENT_SCREENSHOT_REFERENCE_ONLY",
      image_count: 2,
      account_category_verified: false,
      historical_applicability: "UNVERIFIED",
      specs_confirmed: false,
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
};

test("broker notes cannot parse copied costs or live unlock", () => {
  assert.equal(parseBrokerNotes(valid).historical_applicability, "UNVERIFIED");
  assert.throws(() => parseBrokerNotes({ ...valid, live_unlocked: true }));
  assert.throws(() =>
    parseBrokerNotes({ ...valid, historical_applicability: "VERIFIED" }),
  );
  assert.throws(() =>
    parseBrokerNotes({
      ...valid,
      files: [{ ...valid.files[0], commission_usd_per_lot_side: "0.00" }],
    }),
  );
  assert.throws(() =>
    parseBrokerNotes({
      ...valid,
      files: [{ ...valid.files[0], account_category_verified: true }],
    }),
  );
});
