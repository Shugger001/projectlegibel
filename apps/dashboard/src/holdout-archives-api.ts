export type HoldoutArchives = {
  status: string;
  completeness: string;
  symbol: string;
  required_count: number;
  missing_count: number;
  skipped: boolean;
  skip_reason: string | null;
  session_schedule: "UNVERIFIED";
  research_import_eligible: false;
  backtest_eligible: false;
  execution_eligible: false;
  empirical_acceptance: false;
  live_unlocked: false;
  dispatch: "NOT_ATTEMPTED";
};

function object(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== "object" || Array.isArray(value))
    throw Error("Invalid holdout-archives response");
  return value as Record<string, unknown>;
}

export function parseHoldoutArchives(value: unknown): HoldoutArchives {
  const data = object(value);
  if (
    typeof data.status !== "string" ||
    typeof data.completeness !== "string" ||
    typeof data.symbol !== "string" ||
    typeof data.required_count !== "number" ||
    !Number.isInteger(data.required_count) ||
    (data.required_count as number) < 0 ||
    typeof data.missing_count !== "number" ||
    !Number.isInteger(data.missing_count) ||
    (data.missing_count as number) < 0 ||
    typeof data.skipped !== "boolean" ||
    !(data.skip_reason === null || typeof data.skip_reason === "string") ||
    data.session_schedule !== "UNVERIFIED" ||
    data.research_import_eligible !== false ||
    data.backtest_eligible !== false ||
    data.execution_eligible !== false ||
    data.empirical_acceptance !== false ||
    data.live_unlocked !== false ||
    data.dispatch !== "NOT_ATTEMPTED"
  )
    throw Error("Invalid holdout-archives response");
  return data as HoldoutArchives;
}
