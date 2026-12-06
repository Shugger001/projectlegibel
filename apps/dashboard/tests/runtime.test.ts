import test from "node:test";
import assert from "node:assert/strict";
import { parseRuntime } from "../src/runtime-api.ts";
const empty = {
  phase: "NOT_MANAGED",
  checked_at: null,
  services: {},
  execution_eligible: false,
};
test("process supervision cannot imply readiness or trading approval", () => {
  assert.equal(parseRuntime(empty).phase, "NOT_MANAGED");
  assert.throws(() => parseRuntime({ ...empty, phase: "RUNNING" }));
  assert.throws(() => parseRuntime({ ...empty, execution_eligible: true }));
  const service = { state: "RUNNING", restarts: 0, listening: true };
  const running = {
    ...empty,
    phase: "RUNNING",
    checked_at: "2026-11-09T15:00:00Z",
    services: { api: service, dashboard: service, receiver: service },
  };
  assert.equal(parseRuntime(running).phase, "RUNNING");
  assert.throws(() =>
    parseRuntime({
      ...running,
      services: {
        ...running.services,
        receiver: { ...service, listening: false },
      },
    }),
  );
});
