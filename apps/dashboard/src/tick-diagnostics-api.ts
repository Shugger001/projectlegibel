export type TickDiagnostics = {
  status: string;
  file_count: number;
  files: DiagnosticFile[];
  import: "NOT_ATTEMPTED";
  research_import_eligible: false;
  backtest_eligible: false;
  execution_eligible: false;
  live_unlocked: false;
  empirical_acceptance: false;
  dispatch: "NOT_ATTEMPTED";
  session_schedule: "UNVERIFIED";
};

type DiagnosticFile = {
  name: string;
  status: string;
  symbol: string;
  rows: number;
  conflicting_timestamp_groups: number;
  session_schedule: "UNVERIFIED";
  research_import_eligible: false;
  backtest_eligible: false;
  execution_eligible: false;
};

function object(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== "object" || Array.isArray(value))
    throw Error("Invalid tick-diagnostics response");
  return value as Record<string, unknown>;
}

export function parseTickDiagnostics(value: unknown): TickDiagnostics {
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
    throw Error("Invalid tick-diagnostics response");
  for (const item of data.files) {
    const file = object(item);
    if (
      typeof file.name !== "string" ||
      typeof file.status !== "string" ||
      typeof file.symbol !== "string" ||
      typeof file.rows !== "number" ||
      !Number.isInteger(file.rows) ||
      (file.rows as number) < 0 ||
      typeof file.conflicting_timestamp_groups !== "number" ||
      !Number.isInteger(file.conflicting_timestamp_groups) ||
      (file.conflicting_timestamp_groups as number) < 0 ||
      file.session_schedule !== "UNVERIFIED" ||
      file.research_import_eligible !== false ||
      file.backtest_eligible !== false ||
      file.execution_eligible !== false
    )
      throw Error("Invalid tick-diagnostics response");
  }
  return data as TickDiagnostics;
}
