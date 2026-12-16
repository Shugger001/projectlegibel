import test from "node:test";
import assert from "node:assert/strict";
import { parseExternalStack } from "../src/external-stack-api.ts";

const valid = {
  status: "EXTERNAL_STACK",
  execution_eligible: false,
  live_unlocked: false,
  dispatch: "NOT_ATTEMPTED",
  empirical_acceptance: false,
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
      orders: "REFUSED",
    },
  },
};

test("external stack cannot parse an order channel or live unlock", () => {
  assert.equal(parseExternalStack(valid).libraries.alpaca.orders, "REFUSED");
  assert.throws(() => parseExternalStack({ ...valid, live_unlocked: true }));
  assert.throws(() =>
    parseExternalStack({
      ...valid,
      libraries: {
        ...valid.libraries,
        alpaca: { ...valid.libraries.alpaca, orders: "ACCEPTED" },
      },
    }),
  );
});
