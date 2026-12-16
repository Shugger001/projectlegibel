export type EvidenceNeeded = {
  status: string;
  file_count: number;
  files: EvidenceFile[];
  import: "NOT_ATTEMPTED";
  research_import_eligible: false;
  backtest_eligible: false;
  execution_eligible: false;
  live_unlocked: false;
  empirical_acceptance: false;
  dispatch: "NOT_ATTEMPTED";
};

type EvidenceFile = {
  name: string;
  status: string;
  symbol_count: number;
  missing_count: number;
  current_pages_are_historical_proof: false;
  backtest_eligible: false;
  execution_eligible: false;
};

function object(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== "object" || Array.isArray(value))
    throw Error("Invalid evidence-needed response");
  return value as Record<string, unknown>;
}

export function parseEvidenceNeeded(value: unknown): EvidenceNeeded {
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
    throw Error("Invalid evidence-needed response");
  for (const item of data.files) {
    const file = object(item);
    if (
      typeof file.name !== "string" ||
      typeof file.status !== "string" ||
      typeof file.symbol_count !== "number" ||
      !Number.isInteger(file.symbol_count) ||
      (file.symbol_count as number) < 0 ||
      typeof file.missing_count !== "number" ||
      !Number.isInteger(file.missing_count) ||
      (file.missing_count as number) < 0 ||
      file.current_pages_are_historical_proof !== false ||
      file.backtest_eligible !== false ||
      file.execution_eligible !== false
    )
      throw Error("Invalid evidence-needed response");
  }
  return data as EvidenceNeeded;
}
