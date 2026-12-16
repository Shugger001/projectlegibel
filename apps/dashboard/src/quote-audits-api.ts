export type QuoteAudits = {
  status: string;
  file_count: number;
  files: AuditFile[];
  import: "NOT_ATTEMPTED";
  research_import_eligible: false;
  backtest_eligible: false;
  execution_eligible: false;
  live_unlocked: false;
  empirical_acceptance: false;
  dispatch: "NOT_ATTEMPTED";
  reconciliation: "UNVERIFIED";
  actual_fills_verified: false;
};

type AuditFile = {
  name: string;
  status: string;
  kind: string;
  count_total: number;
  actual_orders: 0;
  actual_fills_verified: false;
  reconciliation: "UNVERIFIED";
  backtest_eligible: false;
  execution_eligible: false;
};

function object(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== "object" || Array.isArray(value))
    throw Error("Invalid quote-audits response");
  return value as Record<string, unknown>;
}

export function parseQuoteAudits(value: unknown): QuoteAudits {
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
    data.reconciliation !== "UNVERIFIED" ||
    data.actual_fills_verified !== false ||
    !Array.isArray(data.files)
  )
    throw Error("Invalid quote-audits response");
  for (const item of data.files) {
    const file = object(item);
    if (
      typeof file.name !== "string" ||
      typeof file.status !== "string" ||
      typeof file.kind !== "string" ||
      typeof file.count_total !== "number" ||
      !Number.isInteger(file.count_total) ||
      (file.count_total as number) < 0 ||
      file.actual_orders !== 0 ||
      file.actual_fills_verified !== false ||
      file.reconciliation !== "UNVERIFIED" ||
      file.backtest_eligible !== false ||
      file.execution_eligible !== false ||
      "findings" in file ||
      "scenarios" in file
    )
      throw Error("Invalid quote-audits response");
  }
  return data as QuoteAudits;
}
