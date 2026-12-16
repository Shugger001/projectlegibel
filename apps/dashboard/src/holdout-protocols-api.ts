export type HoldoutProtocols = {
  status: string;
  file_count: number;
  files: ProtocolFile[];
  import: "NOT_ATTEMPTED";
  research_import_eligible: false;
  backtest_eligible: false;
  execution_eligible: false;
  live_unlocked: false;
  empirical_acceptance: false;
  dispatch: "NOT_ATTEMPTED";
};

type ProtocolFile = {
  name: string;
  status: string;
  symbol: string;
  timeframe: string;
  holdout_status: string;
  actual_fill_status: string;
  required_archive_count: number;
  backtest_eligible: false;
  execution_eligible: false;
};

function object(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== "object" || Array.isArray(value))
    throw Error("Invalid holdout-protocols response");
  return value as Record<string, unknown>;
}

export function parseHoldoutProtocols(value: unknown): HoldoutProtocols {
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
    !Array.isArray(data.files)
  )
    throw Error("Invalid holdout-protocols response");
  for (const item of data.files) {
    const file = object(item);
    if (
      typeof file.name !== "string" ||
      typeof file.status !== "string" ||
      typeof file.symbol !== "string" ||
      typeof file.timeframe !== "string" ||
      typeof file.holdout_status !== "string" ||
      typeof file.actual_fill_status !== "string" ||
      typeof file.required_archive_count !== "number" ||
      !Number.isInteger(file.required_archive_count) ||
      (file.required_archive_count as number) < 0 ||
      file.backtest_eligible !== false ||
      file.execution_eligible !== false ||
      "scenarios" in file ||
      "outcomes" in file
    )
      throw Error("Invalid holdout-protocols response");
  }
  return data as HoldoutProtocols;
}
