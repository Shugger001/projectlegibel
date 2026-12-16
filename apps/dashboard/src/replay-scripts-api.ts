export type ReplayScripts = {
  status: string;
  file_count: number;
  files: ScriptFile[];
  import: "NOT_ATTEMPTED";
  research_import_eligible: false;
  backtest_eligible: false;
  execution_eligible: false;
  live_unlocked: false;
  empirical_acceptance: false;
  dispatch: "NOT_ATTEMPTED";
};

type ScriptFile = {
  name: string;
  status: string;
  byte_count: number;
  backtest_eligible: false;
  execution_eligible: false;
};

function object(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== "object" || Array.isArray(value))
    throw Error("Invalid replay-scripts response");
  return value as Record<string, unknown>;
}

export function parseReplayScripts(value: unknown): ReplayScripts {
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
    throw Error("Invalid replay-scripts response");
  for (const item of data.files) {
    const file = object(item);
    if (
      typeof file.name !== "string" ||
      typeof file.status !== "string" ||
      typeof file.byte_count !== "number" ||
      !Number.isInteger(file.byte_count) ||
      (file.byte_count as number) < 0 ||
      file.backtest_eligible !== false ||
      file.execution_eligible !== false ||
      "source" in file
    )
      throw Error("Invalid replay-scripts response");
  }
  return data as ReplayScripts;
}
