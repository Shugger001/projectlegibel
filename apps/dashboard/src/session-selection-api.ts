export type SessionSelection = {
  status: string;
  file_count: number;
  files: SelectionFile[];
  import: "NOT_ATTEMPTED";
  research_import_eligible: false;
  backtest_eligible: false;
  execution_eligible: false;
  live_unlocked: false;
  empirical_acceptance: false;
  dispatch: "NOT_ATTEMPTED";
};

type SelectionFile = {
  name: string;
  status: string;
  session_count: number;
  jointly_complete_sessions: number;
  incomplete_sessions: number;
  backtest_eligible: false;
  execution_eligible: false;
};

function object(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== "object" || Array.isArray(value))
    throw Error("Invalid session-selection response");
  return value as Record<string, unknown>;
}

export function parseSessionSelection(value: unknown): SessionSelection {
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
    throw Error("Invalid session-selection response");
  for (const item of data.files) {
    const file = object(item);
    if (
      typeof file.name !== "string" ||
      typeof file.status !== "string" ||
      typeof file.session_count !== "number" ||
      !Number.isInteger(file.session_count) ||
      (file.session_count as number) < 0 ||
      typeof file.jointly_complete_sessions !== "number" ||
      !Number.isInteger(file.jointly_complete_sessions) ||
      (file.jointly_complete_sessions as number) < 0 ||
      typeof file.incomplete_sessions !== "number" ||
      !Number.isInteger(file.incomplete_sessions) ||
      (file.incomplete_sessions as number) < 0 ||
      file.backtest_eligible !== false ||
      file.execution_eligible !== false ||
      "sessions" in file
    )
      throw Error("Invalid session-selection response");
  }
  return data as SessionSelection;
}
