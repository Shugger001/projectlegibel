import test from "node:test";
import assert from "node:assert/strict";
import { parseLiveReadiness } from "../src/live-readiness-api.ts";

const valid = {
  phase: 11,
  status: "LIVE_LOCKED",
  live_unlocked: false,
  execution_eligible: false,
  command_channel_armed: false,
  empirical_acceptance: false,
  demo_dispatch: "NOT_ATTEMPTED",
  emergency_stop_engaged: true,
  outstanding_defects: ["licensed_bid_ask_history"],
  remaining_risks: ["Reconciliation remains UNVERIFIED"],
  note: "This report is not authorization to enable live trading.",
  holdout: {
    completeness: "OPERATOR_SKIPPED",
    status: "HOLDOUT_ARCHIVES_SKIPPED",
    skipped: true,
    execution_eligible: false,
    empirical_acceptance: false,
  },
  framework: {
    intent_lifecycle: true,
    authenticated_commands: true,
    ambiguous_no_retry: true,
    live_mode_unlock: false,
  },
};

test("live-readiness cannot parse an unlocked or armed report", () => {
  assert.equal(parseLiveReadiness(valid).status, "LIVE_LOCKED");
  assert.throws(() => parseLiveReadiness({ ...valid, live_unlocked: true }));
  assert.throws(() =>
    parseLiveReadiness({ ...valid, command_channel_armed: true }),
  );
  assert.throws(() =>
    parseLiveReadiness({
      ...valid,
      framework: { ...valid.framework, live_mode_unlock: true },
    }),
  );
  assert.throws(() =>
    parseLiveReadiness({
      ...valid,
      holdout: { ...valid.holdout, execution_eligible: true },
    }),
  );
  assert.equal(
    parseLiveReadiness(valid).holdout?.completeness,
    "OPERATOR_SKIPPED",
  );
});
