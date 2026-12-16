import test from "node:test";
import assert from "node:assert/strict";
import { parseDispatchFreeze } from "../src/dispatch-freeze-api.ts";

const valid = {
  status: "NO_AMBIGUOUS_INTENTS",
  ambiguous_count: 0,
  unacked_count: 0,
  latest_command_id: null,
  latest_state: null,
  retry_permitted: false,
  execution_eligible: false,
  live_unlocked: false,
  dispatch: "NOT_ATTEMPTED",
  reconciliation: "UNVERIFIED",
};

test("dispatch freeze cannot parse retry or live unlock", () => {
  assert.equal(parseDispatchFreeze(valid).retry_permitted, false);
  assert.throws(() => parseDispatchFreeze({ ...valid, retry_permitted: true }));
  assert.throws(() => parseDispatchFreeze({ ...valid, live_unlocked: true }));
  assert.throws(() =>
    parseDispatchFreeze({ ...valid, reconciliation: "VERIFIED" }),
  );
  assert.throws(() =>
    parseDispatchFreeze({ ...valid, dispatch: "DISPATCHED" }),
  );
});
