import test from "node:test";
import assert from "node:assert/strict";
import { parseModelStudies } from "../src/model-studies-api.ts";

const valid = {
  status: "DRAFT_OFFLINE_MODELS",
  study_count: 1,
  studies: [
    {
      id: 1,
      study_state: "EVALUATED",
      validation_status: "DRAFT",
      input_sha256: "a".repeat(64),
      implementation_sha256: "b".repeat(64),
      artifact_sha256: "c".repeat(64),
      failure_code: null,
      execution_eligible: false,
      inference_eligible: false,
    },
  ],
  execution_eligible: false,
  live_unlocked: false,
  empirical_acceptance: false,
  inference_eligible: false,
  dispatch: "NOT_ATTEMPTED",
};

test("model studies cannot parse reports or live unlock", () => {
  assert.equal(parseModelStudies(valid).inference_eligible, false);
  assert.throws(() => parseModelStudies({ ...valid, live_unlocked: true }));
  assert.throws(() =>
    parseModelStudies({ ...valid, inference_eligible: true }),
  );
  assert.throws(() =>
    parseModelStudies({
      ...valid,
      studies: [{ ...valid.studies[0], result: { net_pnl: "0" } }],
    }),
  );
});
