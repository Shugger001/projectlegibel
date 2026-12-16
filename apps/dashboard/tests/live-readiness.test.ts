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
  producers: {
    broker: {
      status: "STALE_OR_UNAVAILABLE",
      execution_eligible: false,
      live_unlocked: false,
    },
    calendar: {
      status: "STALE_OR_UNAVAILABLE",
      execution_eligible: false,
      live_unlocked: false,
    },
  },
  external_stack: {
    status: "EXTERNAL_STACK",
    execution_eligible: false,
    live_unlocked: false,
    libraries: {
      openbb: {
        status: "LIBRARY_NOT_INSTALLED",
        execution_eligible: false,
        live_unlocked: false,
      },
      gs_quant: {
        status: "LIBRARY_NOT_INSTALLED",
        execution_eligible: false,
        live_unlocked: false,
      },
      agent_skills: {
        status: "SKILLS_PRESENT",
        execution_eligible: false,
        live_unlocked: false,
      },
      alpaca: {
        status: "CREDENTIALS_MISSING",
        execution_eligible: false,
        live_unlocked: false,
      },
    },
  },
  socratic_gate: {
    status: "SOCRATIC_GATE",
    passing_unlocks_live: false,
    dispatch: "NOT_ATTEMPTED",
    execution_eligible: false,
    live_unlocked: false,
  },
  empirical: {
    status: "BLOCKED",
    empirical_acceptance: false,
    execution_eligible: false,
    live_unlocked: false,
    missing: ["licensed_bid_ask_history"],
    unverified: [],
    present_unreviewed: [],
    requirements: { licensed_bid_ask_history: "MISSING" },
  },
  intent_ledger: {
    status: "NO_INTENTS",
    count: 0,
    latest: null,
    dispatch: "NOT_ATTEMPTED",
    execution_eligible: false,
    live_unlocked: false,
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
  assert.throws(() =>
    parseLiveReadiness({
      ...valid,
      producers: {
        ...valid.producers,
        broker: { ...valid.producers.broker, execution_eligible: true },
      },
    }),
  );
  assert.throws(() =>
    parseLiveReadiness({
      ...valid,
      socratic_gate: { ...valid.socratic_gate, live_unlocked: true },
    }),
  );
  assert.throws(() =>
    parseLiveReadiness({
      ...valid,
      external_stack: {
        ...valid.external_stack,
        libraries: {
          ...valid.external_stack.libraries,
          alpaca: {
            ...valid.external_stack.libraries.alpaca,
            execution_eligible: true,
          },
        },
      },
    }),
  );
  assert.throws(() =>
    parseLiveReadiness({
      ...valid,
      intent_ledger: { ...valid.intent_ledger, live_unlocked: true },
    }),
  );
  assert.throws(() =>
    parseLiveReadiness({
      ...valid,
      intent_ledger: { ...valid.intent_ledger, dispatch: "DISPATCHED" },
    }),
  );
  assert.throws(() =>
    parseLiveReadiness({
      ...valid,
      empirical: { ...valid.empirical, empirical_acceptance: true },
    }),
  );
});
