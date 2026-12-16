export type HoldoutResults = {
  status: string;
  file_count: number;
  files: ResultFile[];
  import: "NOT_ATTEMPTED";
  research_import_eligible: false;
  backtest_eligible: false;
  execution_eligible: false;
  live_unlocked: false;
  empirical_acceptance: false;
  dispatch: "NOT_ATTEMPTED";
  actual_fills_verified: false;
};

type ResultFile = {
  name: string;
  status: string;
  session_count: number;
  scenario_count: number;
  source_tick_count: number;
  actual_fills_verified: false;
  backtest_eligible: false;
  execution_eligible: false;
};

function object(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== "object" || Array.isArray(value))
    throw Error("Invalid holdout-results response");
  return value as Record<string, unknown>;
}

export function parseHoldoutResults(value: unknown): HoldoutResults {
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
    data.actual_fills_verified !== false ||
    !Array.isArray(data.files)
  )
    throw Error("Invalid holdout-results response");
  for (const item of data.files) {
    const file = object(item);
    if (
      typeof file.name !== "string" ||
      typeof file.status !== "string" ||
      typeof file.session_count !== "number" ||
      !Number.isInteger(file.session_count) ||
      (file.session_count as number) < 0 ||
      typeof file.scenario_count !== "number" ||
      !Number.isInteger(file.scenario_count) ||
      (file.scenario_count as number) < 0 ||
      typeof file.source_tick_count !== "number" ||
      !Number.isInteger(file.source_tick_count) ||
      (file.source_tick_count as number) < 0 ||
      file.actual_fills_verified !== false ||
      file.backtest_eligible !== false ||
      file.execution_eligible !== false ||
      "scenarios" in file ||
      "outcomes" in file ||
      "net_pnl" in file
    )
      throw Error("Invalid holdout-results response");
  }
  return data as HoldoutResults;
}
