import test from "node:test";
import assert from "node:assert/strict";
import {
  parseSocraticQuestions,
  parseSocraticReview,
} from "../src/socratic-api.ts";

const questions = {
  status: "SOCRATIC_GATE",
  questions: [
    { id: "thesis", prompt: "Why?" },
    { id: "invalidation", prompt: "What stops you?" },
  ],
  passing_unlocks_live: false,
  dispatch: "NOT_ATTEMPTED",
  execution_eligible: false,
  live_unlocked: false,
  note: "A completed grill is not a trade approval.",
};

const review = {
  status: "PASSED",
  command_id: "11111111-1111-1111-1111-111111111111",
  reason_codes: [],
  passing_unlocks_live: false,
  dispatch: "NOT_ATTEMPTED",
  execution_eligible: false,
  live_unlocked: false,
  note: "Passing the grill does not authorize orders.",
};

test("socratic questions cannot unlock live trading", () => {
  assert.equal(parseSocraticQuestions(questions).live_unlocked, false);
  assert.throws(() =>
    parseSocraticQuestions({ ...questions, live_unlocked: true }),
  );
  assert.throws(() =>
    parseSocraticQuestions({ ...questions, execution_eligible: true }),
  );
  assert.throws(() =>
    parseSocraticQuestions({ ...questions, dispatch: "DISPATCHED" }),
  );
});

test("a passed grill still cannot dispatch", () => {
  assert.equal(parseSocraticReview(review).execution_eligible, false);
  assert.throws(() =>
    parseSocraticReview({ ...review, live_unlocked: true }),
  );
  assert.throws(() =>
    parseSocraticReview({ ...review, execution_eligible: true }),
  );
  assert.throws(() =>
    parseSocraticReview({ ...review, passing_unlocks_live: true }),
  );
});
