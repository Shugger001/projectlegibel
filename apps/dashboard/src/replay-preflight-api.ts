export type ReplayPreflight = {
  status: string;
  file_count: number;
  files: PreflightFile[];
  import: "NOT_ATTEMPTED";
  research_import_eligible: false;
  backtest_eligible: false;
  execution_eligible: false;
  live_unlocked: false;
  empirical_acceptance: false;
  dispatch: "NOT_ATTEMPTED";
  availability: "UNVERIFIED";
};

type PreflightFile = {
  name: string;
  status: string;
  symbol_count: number;
  session_count: number;
  candles_missing_availability: number;
  candles_with_off_grid_prices: number;
  availability: "UNVERIFIED";
  backtest_eligible: false;
  execution_eligible: false;
};

function object(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== "object" || Array.isArray(value))
    throw Error("Invalid replay-preflight response");
  return value as Record<string, unknown>;
}

export function parseReplayPreflight(value: unknown): ReplayPreflight {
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
    data.availability !== "UNVERIFIED" ||
    !Array.isArray(data.files)
  )
    throw Error("Invalid replay-preflight response");
  for (const item of data.files) {
    const file = object(item);
    if (
      typeof file.name !== "string" ||
      typeof file.status !== "string" ||
      typeof file.symbol_count !== "number" ||
      !Number.isInteger(file.symbol_count) ||
      (file.symbol_count as number) < 0 ||
      typeof file.session_count !== "number" ||
      !Number.isInteger(file.session_count) ||
      (file.session_count as number) < 0 ||
      typeof file.candles_missing_availability !== "number" ||
      !Number.isInteger(file.candles_missing_availability) ||
      (file.candles_missing_availability as number) < 0 ||
      typeof file.candles_with_off_grid_prices !== "number" ||
      !Number.isInteger(file.candles_with_off_grid_prices) ||
      (file.candles_with_off_grid_prices as number) < 0 ||
      file.availability !== "UNVERIFIED" ||
      file.backtest_eligible !== false ||
      file.execution_eligible !== false
    )
      throw Error("Invalid replay-preflight response");
  }
  return data as ReplayPreflight;
}
