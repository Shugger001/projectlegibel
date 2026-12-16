export type ConditionalReplays = {
  status: string;
  file_count: number;
  files: ReplayFile[];
  import: "NOT_ATTEMPTED";
  research_import_eligible: false;
  backtest_eligible: false;
  execution_eligible: false;
  live_unlocked: false;
  empirical_acceptance: false;
  dispatch: "NOT_ATTEMPTED";
  actual_fills_verified: false;
};

type ReplayFile = {
  name: string;
  status: string;
  symbol: string;
  executed_orders: 0;
  candidate_count: number;
  backtest_eligible: false;
  execution_eligible: false;
};

function object(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== "object" || Array.isArray(value))
    throw Error("Invalid conditional-replays response");
  return value as Record<string, unknown>;
}

export function parseConditionalReplays(value: unknown): ConditionalReplays {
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
    throw Error("Invalid conditional-replays response");
  for (const item of data.files) {
    const file = object(item);
    if (
      typeof file.name !== "string" ||
      typeof file.status !== "string" ||
      typeof file.symbol !== "string" ||
      file.executed_orders !== 0 ||
      typeof file.candidate_count !== "number" ||
      !Number.isInteger(file.candidate_count) ||
      (file.candidate_count as number) < 0 ||
      file.backtest_eligible !== false ||
      file.execution_eligible !== false ||
      "sessions" in file ||
      "financial_performance" in file
    )
      throw Error("Invalid conditional-replays response");
  }
  return data as ConditionalReplays;
}
