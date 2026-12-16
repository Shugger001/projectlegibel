export type VendorImports = {
  status: string;
  file_count: number;
  files: ImportFile[];
  import: "NOT_ATTEMPTED";
  research_import_eligible: false;
  backtest_eligible: false;
  execution_eligible: false;
  live_unlocked: false;
  empirical_acceptance: false;
  dispatch: "NOT_ATTEMPTED";
  actual_fills_verified: false;
};

type ImportFile = {
  name: string;
  status: string;
  evidence_count: number;
  actual_fills_verified: false;
  backtest_eligible: false;
  execution_eligible: false;
};

function object(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== "object" || Array.isArray(value))
    throw Error("Invalid vendor-imports response");
  return value as Record<string, unknown>;
}

export function parseVendorImports(value: unknown): VendorImports {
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
    throw Error("Invalid vendor-imports response");
  for (const item of data.files) {
    const file = object(item);
    if (
      typeof file.name !== "string" ||
      typeof file.status !== "string" ||
      typeof file.evidence_count !== "number" ||
      !Number.isInteger(file.evidence_count) ||
      (file.evidence_count as number) < 0 ||
      file.actual_fills_verified !== false ||
      file.backtest_eligible !== false ||
      file.execution_eligible !== false ||
      "content" in file ||
      "scenarios" in file
    )
      throw Error("Invalid vendor-imports response");
  }
  return data as VendorImports;
}
