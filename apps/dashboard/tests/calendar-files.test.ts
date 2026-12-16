import test from "node:test";
import assert from "node:assert/strict";
import { parseCalendarFiles } from "../src/calendar-files-api.ts";

const valid = {
  status: "UNAUTHORIZED_LAYOUT",
  file_count: 1,
  files: [
    {
      name: "forex-factory-week.json",
      layout: "UNAUTHORIZED_LAYOUT",
      row_count: 120,
      attested: false,
    },
  ],
  fetch: "NOT_ATTEMPTED",
  import: "NOT_ATTEMPTED",
  execution_eligible: false,
  live_unlocked: false,
  dispatch: "NOT_ATTEMPTED",
};

test("calendar files cannot parse a fetch or live unlock", () => {
  assert.equal(parseCalendarFiles(valid).fetch, "NOT_ATTEMPTED");
  assert.throws(() => parseCalendarFiles({ ...valid, fetch: "RETRIEVED" }));
  assert.throws(() => parseCalendarFiles({ ...valid, import: "ACCEPTED" }));
  assert.throws(() => parseCalendarFiles({ ...valid, live_unlocked: true }));
  assert.throws(() =>
    parseCalendarFiles({ ...valid, execution_eligible: true }),
  );
});
