export type BrokerNotes = {
  status: string;
  file_count: number;
  files: NoteFile[];
  import: "NOT_ATTEMPTED";
  research_import_eligible: false;
  backtest_eligible: false;
  execution_eligible: false;
  live_unlocked: false;
  empirical_acceptance: false;
  dispatch: "NOT_ATTEMPTED";
  historical_applicability: "UNVERIFIED";
};

type NoteFile = {
  name: string;
  status: string;
  image_count: number;
  account_category_verified: false;
  historical_applicability: "UNVERIFIED";
  specs_confirmed: false;
  backtest_eligible: false;
  execution_eligible: false;
};

function object(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== "object" || Array.isArray(value))
    throw Error("Invalid broker-notes response");
  return value as Record<string, unknown>;
}

export function parseBrokerNotes(value: unknown): BrokerNotes {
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
    data.historical_applicability !== "UNVERIFIED" ||
    !Array.isArray(data.files)
  )
    throw Error("Invalid broker-notes response");
  for (const item of data.files) {
    const file = object(item);
    if (
      typeof file.name !== "string" ||
      typeof file.status !== "string" ||
      typeof file.image_count !== "number" ||
      !Number.isInteger(file.image_count) ||
      (file.image_count as number) < 0 ||
      file.account_category_verified !== false ||
      file.historical_applicability !== "UNVERIFIED" ||
      file.specs_confirmed !== false ||
      file.backtest_eligible !== false ||
      file.execution_eligible !== false ||
      "commission_usd_per_lot_side" in file ||
      "tick_value_usd_per_lot" in file ||
      "visible_symbols" in file
    )
      throw Error("Invalid broker-notes response");
  }
  return data as BrokerNotes;
}
