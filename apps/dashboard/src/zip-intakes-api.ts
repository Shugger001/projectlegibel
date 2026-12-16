export type ZipIntakes = {
  status: string;
  file_count: number;
  files: IntakeFile[];
  import: "NOT_ATTEMPTED";
  research_import_eligible: false;
  backtest_eligible: false;
  execution_eligible: false;
  live_unlocked: false;
  empirical_acceptance: false;
  dispatch: "NOT_ATTEMPTED";
};

type IntakeFile = {
  name: string;
  status: string;
  archive: string;
  rows: number;
  rights_attestation: string;
  availability_basis: string;
  backtest_eligible: false;
  execution_eligible: false;
};

function object(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== "object" || Array.isArray(value))
    throw Error("Invalid zip-intakes response");
  return value as Record<string, unknown>;
}

export function parseZipIntakes(value: unknown): ZipIntakes {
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
    throw Error("Invalid zip-intakes response");
  for (const item of data.files) {
    const file = object(item);
    if (
      typeof file.name !== "string" ||
      typeof file.status !== "string" ||
      typeof file.archive !== "string" ||
      typeof file.rows !== "number" ||
      !Number.isInteger(file.rows) ||
      (file.rows as number) < 0 ||
      typeof file.rights_attestation !== "string" ||
      typeof file.availability_basis !== "string" ||
      file.backtest_eligible !== false ||
      file.execution_eligible !== false ||
      file.rights_attestation === "RECORDED"
    )
      throw Error("Invalid zip-intakes response");
  }
  return data as ZipIntakes;
}
