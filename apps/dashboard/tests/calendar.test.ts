import test from "node:test";
import assert from "node:assert/strict";
import {
  parseCalendarStatus,
  parseNewsAssessment,
} from "../src/calendar-api.ts";
const checked = "2026-11-07T10:00:00Z";
const missing = {
  status: "MISSING",
  source: "manual_calendar",
  latest_import_id: null,
  event_count: null,
  failure_code: null,
  checked_at: checked,
  execution_eligible: false,
};
const blocked = {
  restricted: true,
  action: "AVOID_NEWS",
  reason_codes: ["CALENDAR_PROVIDER_UNAVAILABLE_OR_INVALID"],
  currencies: ["EUR", "USD"],
  checked_at: checked,
  execution_eligible: false,
  existing_position_action: "NONE",
  policy: { pre_seconds: 1800, post_seconds: 900, maximum_age_seconds: 900 },
};
test("a missing calendar is unavailable, not zero events", () => {
  assert.equal(parseCalendarStatus(missing).event_count, null);
  assert.throws(() => parseCalendarStatus({ ...missing, event_count: 0 }));
  assert.throws(() =>
    parseCalendarStatus({ ...missing, execution_eligible: true }),
  );
  assert.throws(() => parseCalendarStatus({ detail: "Database unavailable" }));
});
test("available calendar requires consistent identity and freshness", () => {
  const available = {
    ...missing,
    status: "AVAILABLE_MANUAL_SNAPSHOT",
    latest_import_id: 1,
    event_count: 0,
    retrieved_at: "2026-11-07T09:59:00Z",
    valid_until: "2026-11-07T10:05:00Z",
  };
  assert.equal(parseCalendarStatus(available).event_count, 0);
  assert.throws(() =>
    parseCalendarStatus({ ...available, retrieved_at: "2026-11-07T10:01:00Z" }),
  );
  assert.throws(() =>
    parseCalendarStatus({ ...available, valid_until: checked }),
  );
  assert.throws(() =>
    parseCalendarStatus({ ...available, latest_import_id: null }),
  );
});
test("news assessments cannot authorize trading or close existing positions", () => {
  assert.equal(parseNewsAssessment(blocked).restricted, true);
  assert.throws(() =>
    parseNewsAssessment({ ...blocked, execution_eligible: true }),
  );
  assert.throws(() =>
    parseNewsAssessment({ ...blocked, existing_position_action: "CLOSE" }),
  );
  assert.throws(() => parseNewsAssessment({ ...blocked, restricted: false }));
  assert.throws(() => parseNewsAssessment({ ...blocked, action: null }));
});
test("contradictory clearance and malformed policy fail closed", () => {
  const clear = {
    ...blocked,
    restricted: false,
    action: null,
    reason_codes: ["CALENDAR_POLICY_CLEAR"],
  };
  assert.equal(parseNewsAssessment(clear).restricted, false);
  assert.throws(() =>
    parseNewsAssessment({ ...clear, reason_codes: ["PRE_NEWS_WINDOW"] }),
  );
  assert.throws(() =>
    parseNewsAssessment({
      ...blocked,
      reason_codes: ["CALENDAR_POLICY_CLEAR"],
    }),
  );
  assert.throws(() =>
    parseNewsAssessment({
      ...blocked,
      policy: { ...blocked.policy, pre_seconds: -1 },
    }),
  );
  assert.throws(() =>
    parseNewsAssessment({ ...blocked, checked_at: "2026-11-07" }),
  );
});
