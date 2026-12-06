import test from "node:test";
import assert from "node:assert/strict";
import { currentBridgeState, parseBridgeStatus } from "../src/bridge-api.ts";
const timestamp = "2026-11-07T18:00:00Z";
const now = Date.parse(timestamp);
const empty = {
  state: "NOT_CONNECTED",
  received_at: null,
  captured_at: null,
  valid_until: null,
  data: null,
  symbols: [],
  position_count: null,
  execution_eligible: false,
  reconciliation: "UNVERIFIED",
};
const fresh = {
  ...empty,
  state: "FRESH_OBSERVATION",
  received_at: timestamp,
  captured_at: timestamp,
  valid_until: "2026-11-07T18:00:01Z",
  symbols: ["TEST_ONLY"],
  position_count: 0,
  data: {
    account: {
      currency: "USD",
      balance: "1000.0",
      equity: "1000.0",
      free_margin: "1000.0",
      observed_at: timestamp,
    },
    quotes: [
      {
        symbol: "TEST_ONLY",
        bid: "1.1000",
        ask: "1.1001",
        spread: "0.0001",
        observed_at: "2026-11-07T17:59:59Z",
      },
    ],
    positions: [],
  },
};
test("bridge unavailable metrics remain unknown and never authorize execution", () => {
  assert.equal(parseBridgeStatus(empty).position_count, null);
  assert.throws(() => parseBridgeStatus({ ...empty, position_count: 0 }));
  assert.throws(() =>
    parseBridgeStatus({ ...empty, execution_eligible: true }),
  );
  assert.throws(() => parseBridgeStatus({ ...empty, data: fresh.data }));
  assert.throws(() => parseBridgeStatus({ ...empty, state: "LIVE" }));
});
test("fresh data uses exact decimals, consistent identities and source expiry", () => {
  const parsed = parseBridgeStatus(fresh);
  assert.equal(parsed.data?.quotes[0].bid, "1.1000");
  assert.equal(currentBridgeState(parsed, now + 1000), "FRESH_OBSERVATION");
  assert.equal(currentBridgeState(parsed, now + 1001), "STALE_BROKER_QUOTES");
  assert.equal(currentBridgeState(parsed, now + 16000), "DISCONNECTED");
  assert.equal(currentBridgeState(parsed, now - 1), "DISCONNECTED");
  assert.throws(() =>
    parseBridgeStatus({ ...fresh, valid_until: "2026-11-07T18:00:02Z" }),
  );
  assert.throws(() => parseBridgeStatus({ ...fresh, position_count: 1 }));
  assert.throws(() =>
    parseBridgeStatus({
      ...fresh,
      data: {
        ...fresh.data,
        quotes: [{ ...fresh.data.quotes[0], spread: "0.01" }],
      },
    }),
  );
  assert.throws(() =>
    parseBridgeStatus({
      ...fresh,
      data: { ...fresh.data, account: { ...fresh.data.account, equity: 1000 } },
    }),
  );
});
test("invalid or incomplete bridge responses cannot display account data", () => {
  assert.throws(() =>
    parseBridgeStatus({ ...empty, state: "FRESH_OBSERVATION" }),
  );
  assert.throws(() => parseBridgeStatus({ ...empty, received_at: "invalid" }));
  assert.throws(() =>
    parseBridgeStatus({
      ...fresh,
      data: {
        ...fresh.data,
        quotes: [{ ...fresh.data.quotes[0], bid: "NaN" }],
      },
    }),
  );
  assert.throws(() =>
    parseBridgeStatus({
      ...fresh,
      data: {
        ...fresh.data,
        quotes: [{ ...fresh.data.quotes[0], bid: "1.1002" }],
      },
    }),
  );
});
