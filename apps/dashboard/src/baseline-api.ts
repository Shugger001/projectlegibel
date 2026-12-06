export type Cashflow = {
  deal_count: number;
  trade_profit: string;
  balance_operations: string;
  commission: string;
  swap: string;
  fees: string;
  expected_balance: string;
  observed_balance: string;
  difference: string;
};
export type HistoryCoverage = {
  state: "CURRENT_WINDOW" | "CURRENT_WINDOW_AND_ARCHIVE" | "CONTIGUOUS_ARCHIVE";
  from: string;
  through: string;
  archived_windows: number;
  archive_head: string | null;
};
export type BaselineStatus = {
  state: string;
  baseline_at: string | null;
  currency: string | null;
  starting_balance: string | null;
  cashflow: Cashflow | null;
  coverage?: HistoryCoverage | null;
  checked_at: string;
  valid_until: string | null;
  reconciliation: "UNVERIFIED";
  execution_eligible: false;
};
export const baselineCopy: Record<string, string> = {
  HISTORY_ARCHIVE_UNAVAILABLE: "Saved history could not be verified",
  HISTORY_ARCHIVE_LIMIT: "Saved history exceeds the supported review limits",
  HISTORY_ARCHIVE_IDENTITY_MISMATCH:
    "Saved history belongs to a different account",
  HISTORY_CLOCK_ORDER_REQUIRES_REVIEW: "History timestamps require review",
  HISTORY_RECORD_DISAPPEARED:
    "A previously reported deal is missing from overlapping history",
  HISTORY_LATE_RECORD_REQUIRES_REVIEW:
    "Newly reported older activity requires review",
  HISTORY_REVISION_REQUIRES_REVIEW:
    "Previously recorded broker history changed — review required",
  CASHFLOW_MATCH: "Observed balance matches supported deal cashflows",
  BALANCE_MISMATCH: "Observed balance does not match supported deal cashflows",
  OPEN_EXPOSURE_REQUIRES_REVIEW: "Open positions require reconciliation review",
  PENDING_ORDERS_REQUIRE_REVIEW: "Pending orders require reconciliation review",
  AWAITING_ALIGNED_EVIDENCE:
    "Awaiting closely timed account and history evidence",
  BOUNDARY_ACTIVITY_REQUIRES_REVIEW:
    "Activity near the starting boundary requires review",
  UNSUPPORTED_DEAL_REQUIRES_REVIEW: "Unsupported transaction requires review",
  ORDER_LINK_REQUIRES_REVIEW: "Deal-to-order links require review",
  AMBIGUOUS_DEAL_ORDER: "Deal timing does not establish a safe sequence",
  POSITION_LINEAGE_REQUIRES_REVIEW:
    "Position history or volume requires review",
  ORDER_VOLUME_REQUIRES_REVIEW: "Order fills do not match order volume",
  ORDER_STATE_REQUIRES_REVIEW: "Historical order state requires review",
  BASELINE_MISSING: "No starting baseline recorded",
  BASELINE_INVALID: "Stored baseline failed validation",
  EVIDENCE_UNAVAILABLE: "Current evidence unavailable for comparison",
  AWAITING_POST_BASELINE_EVIDENCE:
    "Awaiting evidence after the starting baseline",
  COVERAGE_GAP: "History no longer covers the starting baseline",
  ACCOUNT_CURRENCY_CHANGED: "Account currency changed — review required",
  ACTIVITY_REQUIRES_REVIEW: "New activity requires reconciliation review",
  UNEXPLAINED_BALANCE_CHANGE:
    "Balance changed without matching activity evidence",
  NO_ACTIVITY_MATCH: "No new activity observed; balance matches the baseline",
};
export function parseBaseline(value: unknown): BaselineStatus {
  if (!value || typeof value !== "object" || Array.isArray(value))
    throw Error("Invalid baseline status");
  const d = value as Record<string, unknown>;
  const stamp = (v: unknown) =>
    typeof v === "string" &&
    /(?:Z|\+00:00)$/.test(v) &&
    Number.isFinite(Date.parse(v));
  if (
    typeof d.state !== "string" ||
    !Object.hasOwn(baselineCopy, d.state) ||
    d.execution_eligible !== false ||
    d.reconciliation !== "UNVERIFIED" ||
    !stamp(d.checked_at) ||
    !(d.valid_until === null || stamp(d.valid_until))
  )
    throw Error("Invalid baseline status");
  if (["BASELINE_MISSING", "BASELINE_INVALID"].includes(d.state)) {
    if (
      d.baseline_at !== null ||
      d.currency !== null ||
      d.starting_balance !== null ||
      d.valid_until !== null
    )
      throw Error("Invalid missing baseline");
  } else if (
    !stamp(d.baseline_at) ||
    typeof d.currency !== "string" ||
    !/^[A-Z]{3}$/.test(d.currency) ||
    typeof d.starting_balance !== "string" ||
    !/^-?\d{1,24}(?:\.\d{1,10})?$/.test(d.starting_balance) ||
    Date.parse(d.baseline_at as string) > Date.parse(d.checked_at as string)
  )
    throw Error("Invalid stored baseline");
  if (
    !["BASELINE_MISSING", "BASELINE_INVALID", "EVIDENCE_UNAVAILABLE"].includes(
      d.state,
    ) &&
    (!stamp(d.valid_until) ||
      Date.parse(d.valid_until as string) <
        Date.parse(d.checked_at as string) ||
      Date.parse(d.valid_until as string) >
        Date.parse(d.checked_at as string) + 2000)
  )
    throw Error("Comparison must expire with source evidence");
  if (d.coverage !== undefined && d.coverage !== null) {
    if (typeof d.coverage !== "object" || Array.isArray(d.coverage))
      throw Error("Invalid history coverage");
    const c = d.coverage as Record<string, unknown>;
    if (
      ![
        "CURRENT_WINDOW",
        "CURRENT_WINDOW_AND_ARCHIVE",
        "CONTIGUOUS_ARCHIVE",
      ].includes(c.state as string) ||
      !stamp(c.from) ||
      !stamp(c.through) ||
      !stamp(d.baseline_at) ||
      Date.parse(c.from as string) !== Date.parse(d.baseline_at as string) ||
      Date.parse(c.through as string) < Date.parse(c.from as string) ||
      Date.parse(c.through as string) > Date.parse(d.checked_at as string) ||
      !Number.isInteger(c.archived_windows) ||
      (c.archived_windows as number) < 0 ||
      (c.archived_windows as number) > 10000 ||
      !(
        c.archive_head === null ||
        (typeof c.archive_head === "string" &&
          /^[0-9a-f]{64}$/.test(c.archive_head))
      )
    )
      throw Error("Invalid history coverage");
  }
  const completed = [
    "CASHFLOW_MATCH",
    "BALANCE_MISMATCH",
    "NO_ACTIVITY_MATCH",
    "UNEXPLAINED_BALANCE_CHANGE",
  ].includes(d.state);
  if (completed) {
    if (
      !d.cashflow ||
      typeof d.cashflow !== "object" ||
      Array.isArray(d.cashflow)
    )
      throw Error("Missing cashflow review");
    const c = d.cashflow as Record<string, unknown>;
    const amount = (v: unknown): bigint => {
      if (typeof v !== "string" || !/^-?\d{1,40}(?:\.\d{1,10})?$/.test(v))
        throw Error("Invalid cashflow decimal");
      const [whole, fraction = ""] = v.replace("-", "").split(".");
      return (
        BigInt(whole + fraction.padEnd(10, "0")) *
        (v.startsWith("-") ? -1n : 1n)
      );
    };
    if (
      !Number.isInteger(c.deal_count) ||
      (c.deal_count as number) < 0 ||
      (c.deal_count as number) > 10000
    )
      throw Error("Invalid reviewed deal count");
    const expected =
      amount(d.starting_balance) +
      amount(c.trade_profit) +
      amount(c.balance_operations) +
      amount(c.commission) +
      amount(c.swap) +
      amount(c.fees);
    const difference = amount(c.observed_balance) - expected;
    if (
      amount(c.expected_balance) !== expected ||
      amount(c.difference) !== difference ||
      ["CASHFLOW_MATCH", "NO_ACTIVITY_MATCH"].includes(d.state) !==
        (difference === 0n) ||
      (["NO_ACTIVITY_MATCH", "UNEXPLAINED_BALANCE_CHANGE"].includes(d.state) &&
        c.deal_count !== 0)
    )
      throw Error("Inconsistent cashflow review");
  } else if (d.cashflow !== null)
    throw Error("Incomplete review must not invent totals");
  return d as BaselineStatus;
}
export function baselineMessage(data: BaselineStatus, now: number): string {
  if (
    data.valid_until &&
    (now > Date.parse(data.valid_until) || now < Date.parse(data.checked_at))
  )
    return baselineCopy.EVIDENCE_UNAVAILABLE;
  return baselineCopy[data.state];
}
