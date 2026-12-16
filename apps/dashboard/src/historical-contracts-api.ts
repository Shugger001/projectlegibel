export type HistoricalContracts = {
  status: string;
  statement_count: number;
  image_count: number;
  files: ContractFile[];
  import: "NOT_ATTEMPTED";
  research_import_eligible: false;
  backtest_eligible: false;
  execution_eligible: false;
  live_unlocked: false;
  empirical_acceptance: false;
  dispatch: "NOT_ATTEMPTED";
  historical_applicability: "UNVERIFIED";
  historical_specs_confirmed: false;
};

type ContractFile = {
  name: string;
  kind: string;
  covers_october_month: boolean;
  covers_november_holdout: boolean;
  eurusd_closed_trades: number;
  backtest_eligible: false;
  execution_eligible: false;
};

function object(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== "object" || Array.isArray(value))
    throw Error("Invalid historical-contracts response");
  return value as Record<string, unknown>;
}

export function parseHistoricalContracts(value: unknown): HistoricalContracts {
  const data = object(value);
  if (
    typeof data.status !== "string" ||
    typeof data.statement_count !== "number" ||
    !Number.isInteger(data.statement_count) ||
    (data.statement_count as number) < 0 ||
    typeof data.image_count !== "number" ||
    !Number.isInteger(data.image_count) ||
    (data.image_count as number) < 0 ||
    data.import !== "NOT_ATTEMPTED" ||
    data.research_import_eligible !== false ||
    data.backtest_eligible !== false ||
    data.execution_eligible !== false ||
    data.live_unlocked !== false ||
    data.empirical_acceptance !== false ||
    data.dispatch !== "NOT_ATTEMPTED" ||
    data.historical_applicability !== "UNVERIFIED" ||
    data.historical_specs_confirmed !== false ||
    !Array.isArray(data.files)
  )
    throw Error("Invalid historical-contracts response");
  for (const item of data.files) {
    const file = object(item);
    if (
      typeof file.name !== "string" ||
      typeof file.kind !== "string" ||
      typeof file.covers_october_month !== "boolean" ||
      typeof file.covers_november_holdout !== "boolean" ||
      typeof file.eurusd_closed_trades !== "number" ||
      !Number.isInteger(file.eurusd_closed_trades) ||
      (file.eurusd_closed_trades as number) < 0 ||
      file.backtest_eligible !== false ||
      file.execution_eligible !== false ||
      "profit" in file ||
      "commission" in file ||
      "balance" in file
    )
      throw Error("Invalid historical-contracts response");
  }
  return data as HistoricalContracts;
}
