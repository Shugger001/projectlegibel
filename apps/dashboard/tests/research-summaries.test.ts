import test from "node:test";
import assert from "node:assert/strict";
import { parseResearchSummaries } from "../src/research-summaries-api.ts";

const valid = {
  status: "UNVERIFIED_PAIRED_RESEARCH_SUMMARIES",
  file_count: 1,
  files: [
    {
      name: "EURUSD-2026-10.m15-research.json",
      status: "UNVERIFIED_PAIRED_RESEARCH_SUMMARIES",
      symbol: "EURUSD",
      timeframe: "M15",
      candle_count: 3,
      source_ticks: 2,
      gap_count: 0,
      session_schedule: "UNVERIFIED",
      research_import_eligible: false,
      backtest_eligible: false,
      execution_eligible: false,
    },
  ],
  import: "NOT_ATTEMPTED",
  research_import_eligible: false,
  backtest_eligible: false,
  execution_eligible: false,
  live_unlocked: false,
  empirical_acceptance: false,
  dispatch: "NOT_ATTEMPTED",
  session_schedule: "UNVERIFIED",
};

test("research summaries cannot parse candles, sessions, or live unlock", () => {
  assert.equal(parseResearchSummaries(valid).import, "NOT_ATTEMPTED");
  assert.throws(() => parseResearchSummaries({ ...valid, import: "IMPORTED" }));
  assert.throws(() =>
    parseResearchSummaries({ ...valid, backtest_eligible: true }),
  );
  assert.throws(() =>
    parseResearchSummaries({ ...valid, session_schedule: "COMPLETE" }),
  );
  assert.throws(() =>
    parseResearchSummaries({ ...valid, live_unlocked: true }),
  );
  assert.throws(() =>
    parseResearchSummaries({
      ...valid,
      files: [{ ...valid.files[0], candles: [] }],
    }),
  );
});
