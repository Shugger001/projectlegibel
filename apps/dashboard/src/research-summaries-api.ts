export type ResearchSummaries = {
  status: string;
  file_count: number;
  files: SummaryFile[];
  import: "NOT_ATTEMPTED";
  research_import_eligible: false;
  backtest_eligible: false;
  execution_eligible: false;
  live_unlocked: false;
  empirical_acceptance: false;
  dispatch: "NOT_ATTEMPTED";
  session_schedule: "UNVERIFIED";
};

type SummaryFile = {
  name: string;
  status: string;
  symbol: string;
  timeframe: string;
  candle_count: number;
  source_ticks: number;
  gap_count: number;
  session_schedule: "UNVERIFIED";
  research_import_eligible: false;
  backtest_eligible: false;
  execution_eligible: false;
};

function object(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== "object" || Array.isArray(value))
    throw Error("Invalid research-summaries response");
  return value as Record<string, unknown>;
}

export function parseResearchSummaries(value: unknown): ResearchSummaries {
  const data = object(value);
  if (
    typeof data.status !== "string" ||
    typeof data.file_count !== "number" ||
    !Number.isInteger(data.file_count) ||
    (data.file_count as number) < 0 ||
    data.import !== "NOT_ATTEMPTED" ||
    data.research_import_eligible !== false ||
    data.backtest_eligible !== false ||
    data.execution_eligible !== false ||
    data.live_unlocked !== false ||
    data.empirical_acceptance !== false ||
    data.dispatch !== "NOT_ATTEMPTED" ||
    data.session_schedule !== "UNVERIFIED" ||
    !Array.isArray(data.files)
  )
    throw Error("Invalid research-summaries response");
  for (const item of data.files) {
    const file = object(item);
    if (
      typeof file.name !== "string" ||
      typeof file.status !== "string" ||
      typeof file.symbol !== "string" ||
      typeof file.timeframe !== "string" ||
      typeof file.candle_count !== "number" ||
      !Number.isInteger(file.candle_count) ||
      (file.candle_count as number) < 0 ||
      typeof file.source_ticks !== "number" ||
      !Number.isInteger(file.source_ticks) ||
      (file.source_ticks as number) < 0 ||
      typeof file.gap_count !== "number" ||
      !Number.isInteger(file.gap_count) ||
      (file.gap_count as number) < 0 ||
      file.session_schedule !== "UNVERIFIED" ||
      file.research_import_eligible !== false ||
      file.backtest_eligible !== false ||
      file.execution_eligible !== false ||
      "candles" in file
    )
      throw Error("Invalid research-summaries response");
  }
  return data as ResearchSummaries;
}
