const statuses = [
  "MISSING",
  "REJECTED",
  "CORRUPT_OR_UNAVAILABLE",
  "STALE_OR_FUTURE",
  "UNVERIFIED",
  "AVAILABLE_MANUAL_SNAPSHOT",
] as const;
export type CalendarStatus = {
  status: (typeof statuses)[number];
  source: string;
  latest_import_id: number | null;
  event_count: number | null;
  failure_code: string | null;
  checked_at: string;
  retrieved_at?: string | null;
  valid_until?: string;
  execution_eligible: false;
};
export type NewsAssessment = {
  restricted: boolean;
  action: "AVOID_NEWS" | "WAIT_FOR_STABILIZATION" | null;
  reason_codes: string[];
  currencies: string[];
  checked_at: string;
  execution_eligible: false;
  existing_position_action: "NONE";
  policy: {
    pre_seconds: number;
    post_seconds: number;
    maximum_age_seconds: number;
  };
};
function record(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== "object" || Array.isArray(value))
    throw Error("Invalid calendar response");
  return value as Record<string, unknown>;
}
function stamp(value: unknown): value is string {
  return (
    typeof value === "string" &&
    value.includes("T") &&
    /(Z|[+-]\d\d:\d\d)$/.test(value) &&
    Number.isFinite(Date.parse(value))
  );
}
function count(value: unknown, nullable = false): boolean {
  return (
    (nullable && value === null) ||
    (typeof value === "number" && Number.isSafeInteger(value) && value >= 0)
  );
}
export function parseCalendarStatus(value: unknown): CalendarStatus {
  const d = record(value);
  if (
    !statuses.some((status) => status === d.status) ||
    typeof d.source !== "string" ||
    !d.source.trim() ||
    !stamp(d.checked_at) ||
    !count(d.event_count, true) ||
    !count(d.latest_import_id, true) ||
    (d.latest_import_id !== null && (d.latest_import_id as number) < 1) ||
    (d.failure_code !== null && typeof d.failure_code !== "string") ||
    d.execution_eligible !== false ||
    (d.retrieved_at !== undefined &&
      d.retrieved_at !== null &&
      !stamp(d.retrieved_at)) ||
    (d.valid_until !== undefined && !stamp(d.valid_until))
  )
    throw Error("Invalid calendar status");
  if (
    d.status === "MISSING" &&
    (d.latest_import_id !== null || d.event_count !== null)
  )
    throw Error("Inconsistent missing calendar");
  if (
    d.status === "AVAILABLE_MANUAL_SNAPSHOT" &&
    (d.latest_import_id === null ||
      d.event_count === null ||
      !stamp(d.retrieved_at) ||
      !stamp(d.valid_until))
  )
    throw Error("Incomplete calendar evidence");
  if (d.status !== "MISSING" && d.latest_import_id === null)
    throw Error("Missing import identity");
  if (
    d.status === "AVAILABLE_MANUAL_SNAPSHOT" &&
    (Date.parse(d.retrieved_at as string) >
      Date.parse(d.checked_at as string) ||
      Date.parse(d.valid_until as string) <= Date.parse(d.checked_at as string))
  )
    throw Error("Invalid calendar freshness");
  return d as CalendarStatus;
}
export function parseNewsAssessment(value: unknown): NewsAssessment {
  const d = record(value);
  const p = record(d.policy);
  if (
    typeof d.restricted !== "boolean" ||
    ![null, "AVOID_NEWS", "WAIT_FOR_STABILIZATION"].includes(
      d.action as string | null,
    ) ||
    !Array.isArray(d.reason_codes) ||
    !d.reason_codes.length ||
    !d.reason_codes.every(
      (code) => typeof code === "string" && code.length > 0,
    ) ||
    new Set(d.reason_codes).size !== d.reason_codes.length ||
    !Array.isArray(d.currencies) ||
    d.currencies.length < 2 ||
    !d.currencies.every(
      (currency) => typeof currency === "string" && /^[A-Z]{3}$/.test(currency),
    ) ||
    !stamp(d.checked_at) ||
    d.execution_eligible !== false ||
    d.existing_position_action !== "NONE" ||
    !count(p.pre_seconds) ||
    !count(p.post_seconds) ||
    !count(p.maximum_age_seconds) ||
    (p.maximum_age_seconds as number) < 1 ||
    (d.restricted && d.action === null) ||
    (!d.restricted && d.action !== null)
  )
    throw Error("Invalid calendar assessment");
  if (
    (!d.restricted &&
      (d.reason_codes.length !== 1 ||
        d.reason_codes[0] !== "CALENDAR_POLICY_CLEAR")) ||
    (d.restricted && d.reason_codes.includes("CALENDAR_POLICY_CLEAR"))
  )
    throw Error("Contradictory calendar result");
  return d as NewsAssessment;
}
export const statusCopy: Record<
  CalendarStatus["status"],
  { title: string; detail: string }
> = {
  MISSING: {
    title: "No calendar snapshot",
    detail:
      "No permitted calendar snapshot has been imported. After importing a verified snapshot, check again.",
  },
  REJECTED: {
    title: "Latest calendar import rejected",
    detail:
      "The latest import failed validation. An older snapshot is not used as a fallback.",
  },
  CORRUPT_OR_UNAVAILABLE: {
    title: "Calendar snapshot unavailable",
    detail:
      "The saved calendar could not be verified. New entries remain blocked.",
  },
  STALE_OR_FUTURE: {
    title: "Calendar freshness check failed",
    detail:
      "The snapshot is expired, too old, or has an invalid future retrieval time.",
  },
  UNVERIFIED: {
    title: "Calendar coverage is unverified",
    detail:
      "Source verification and complete currency coverage are required before news checks can clear.",
  },
  AVAILABLE_MANUAL_SNAPSHOT: {
    title: "Manual snapshot available",
    detail:
      "This is an imported snapshot, not a live feed. Currency-specific restrictions and all other trading checks still apply.",
  },
};
const reasons: Record<string, string> = {
  CALENDAR_PROVIDER_UNAVAILABLE_OR_INVALID:
    "Calendar data is missing or could not be verified.",
  CALENDAR_PROVENANCE_OR_COVERAGE_UNVERIFIED:
    "The calendar source or completeness has not been verified.",
  CALENDAR_STALE_OR_FUTURE: "The calendar did not pass the freshness check.",
  CALENDAR_COVERAGE_INSUFFICIENT:
    "Coverage does not include both currencies and the full news window.",
  RELEVANT_RELEASE_TIME_OR_STATE_UNKNOWN:
    "A relevant event has an unknown release time or status.",
  RELEASE_STATE_UNVERIFIED: "A release or cancellation has not been confirmed.",
  PASSED_RELEASE_UNVERIFIED:
    "A scheduled release has passed without confirmed release status.",
  PRE_NEWS_WINDOW:
    "A relevant event is inside the pre-news restriction window.",
  POST_NEWS_WINDOW:
    "A relevant release is inside the post-news restriction window.",
  MARKET_STABILITY_UNVERIFIED_OR_ABNORMAL:
    "Spread and volatility are abnormal or have not been verified as stable.",
  UNSUPPORTED_INSTRUMENT_CURRENCIES:
    "The selected currency pair is not supported by this check.",
  CALENDAR_POLICY_CLEAR:
    "No calendar restriction was found for this pair in this snapshot.",
};
export function newsReason(code: string): string {
  return reasons[code] ?? code.replaceAll("_", " ").toLowerCase();
}
