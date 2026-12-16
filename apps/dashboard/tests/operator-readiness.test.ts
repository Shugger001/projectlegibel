import test from "node:test";
import assert from "node:assert/strict";
import { parseOperatorReadiness } from "../src/operator-readiness-api.ts";

const section = {
  name: "live_trading_lock",
  state: "LIVE_LOCKED",
  evidence: "command channel unarmed",
  blocker: "Live unlock is not implemented as an automatic path.",
  next_action: "None. Keep LIVE_LOCKED.",
  requires_operator: false,
  execution_eligible: false as const,
  live_unlocked: false as const,
  empirical_acceptance: false as const,
};

const valid = {
  status: "OPERATOR_READINESS" as const,
  execution_eligible: false as const,
  live_unlocked: false as const,
  empirical_acceptance: false as const,
  dispatch: "NOT_ATTEMPTED" as const,
  command_channel_armed: false as const,
  sections: [section],
  empirical_items: [
    {
      requirement: "licensed_bid_ask_history",
      state: "MISSING",
      next_action: "File licensed ticks.",
      requires_operator: true as const,
      empirical_acceptance: false as const,
    },
  ],
  session: {
    observation_current: false,
    last_telemetry_state: "DISCONNECTED",
    last_inventory_state: "STALE",
    last_telemetry_at: null,
    last_inventory_at: null,
    sender_started: false as const,
    execution_eligible: false as const,
    live_unlocked: false as const,
  },
};

test("operator readiness cannot parse live unlock or armed dispatch", () => {
  assert.equal(parseOperatorReadiness(valid).status, "OPERATOR_READINESS");
  assert.throws(() =>
    parseOperatorReadiness({ ...valid, live_unlocked: true }),
  );
  assert.throws(() =>
    parseOperatorReadiness({ ...valid, command_channel_armed: true }),
  );
  assert.throws(() =>
    parseOperatorReadiness({ ...valid, empirical_acceptance: true }),
  );
  assert.throws(() =>
    parseOperatorReadiness({
      ...valid,
      session: { ...valid.session, sender_started: true },
    }),
  );
});
