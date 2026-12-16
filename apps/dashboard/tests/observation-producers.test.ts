import test from "node:test";
import assert from "node:assert/strict";
import { parseObservationProducers } from "../src/observation-producers-api.ts";

const valid = {
  status: "OBSERVATION_ONLY",
  ingest: "TELEMETRY_ONLY",
  write: "NOT_ATTEMPTED",
  dispatch: "NOT_ATTEMPTED",
  execution_eligible: false,
  live_unlocked: false,
  empirical_acceptance: false,
  broker: {
    status: "STALE_OR_UNAVAILABLE",
    source: "windows_inventory_journal",
    observation: "STALE",
    execution_eligible: false,
    live_unlocked: false,
  },
  calendar: {
    status: "STALE_OR_UNAVAILABLE",
    source: "manual_calendar",
    observation: "MISSING",
    execution_eligible: false,
    live_unlocked: false,
  },
};

test("observation producers cannot parse write or live unlock", () => {
  assert.equal(parseObservationProducers(valid).write, "NOT_ATTEMPTED");
  assert.throws(() => parseObservationProducers({ ...valid, write: "ARMED" }));
  assert.throws(() =>
    parseObservationProducers({ ...valid, dispatch: "DISPATCHED" }),
  );
  assert.throws(() =>
    parseObservationProducers({ ...valid, ingest: "BIDIRECTIONAL" }),
  );
  assert.throws(() =>
    parseObservationProducers({ ...valid, live_unlocked: true }),
  );
  assert.throws(() =>
    parseObservationProducers({
      ...valid,
      broker: { ...valid.broker, execution_eligible: true },
    }),
  );
});
