import test from "node:test";
import assert from "node:assert/strict";
import { parseCommandChannel } from "../src/command-channel-api.ts";

const valid = {
  status: "CHANNEL_NOT_ARMED",
  channel_armed: false,
  journal: "MISSING",
  seen_commands: 0,
  dispatched: false,
  broker_contacted: false,
  execution_eligible: false,
  live_unlocked: false,
  dispatch: "NOT_ATTEMPTED",
  reason: "CHANNEL_NOT_ARMED",
};

test("command channel cannot parse an armed or live report", () => {
  assert.equal(parseCommandChannel(valid).channel_armed, false);
  assert.throws(() => parseCommandChannel({ ...valid, channel_armed: true }));
  assert.throws(() => parseCommandChannel({ ...valid, dispatched: true }));
  assert.throws(() =>
    parseCommandChannel({ ...valid, broker_contacted: true }),
  );
  assert.throws(() => parseCommandChannel({ ...valid, live_unlocked: true }));
  assert.throws(() =>
    parseCommandChannel({ ...valid, status: "CHANNEL_ARMED" }),
  );
});
