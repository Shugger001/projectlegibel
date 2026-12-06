import { baselineCopy } from "./baseline-api.ts";
export type ReviewHistory = {
  state: "NOT_STARTED" | "UNAVAILABLE" | "VERIFIED_LOG";
  checked_at: string;
  total: number | null;
  archive_required: boolean;
  execution_eligible: false;
  reconciliation: "UNVERIFIED";
  records: {
    sequence: number;
    recorded_at: string;
    state: string;
    reviewed_deals: number | null;
    difference: string | null;
    currency: string;
  }[];
};
export function parseReviewHistory(value: unknown): ReviewHistory {
  if (!value || typeof value !== "object" || Array.isArray(value))
    throw Error("Invalid review history");
  const d = value as Record<string, unknown>;
  const stamp = (v: unknown) =>
    typeof v === "string" &&
    /(?:Z|\+00:00)$/.test(v) &&
    Number.isFinite(Date.parse(v));
  if (
    !["NOT_STARTED", "UNAVAILABLE", "VERIFIED_LOG"].includes(
      d.state as string,
    ) ||
    !stamp(d.checked_at) ||
    typeof d.archive_required !== "boolean" ||
    d.execution_eligible !== false ||
    d.reconciliation !== "UNVERIFIED" ||
    !Array.isArray(d.records) ||
    d.records.length > 20
  )
    throw Error("Invalid review history");
  if (d.state !== "VERIFIED_LOG") {
    if (d.total !== null || d.records.length !== 0 || d.archive_required)
      throw Error("Unverified history cannot display records");
  } else {
    if (
      !Number.isInteger(d.total) ||
      (d.total as number) < d.records.length ||
      (d.total as number) > 10000
    )
      throw Error("Invalid review count");
    d.records.forEach((raw, index) => {
      if (!raw || typeof raw !== "object" || Array.isArray(raw))
        throw Error("Invalid historical review");
      const r = raw as Record<string, unknown>;
      if (
        r.sequence !== (d.total as number) - index ||
        !stamp(r.recorded_at) ||
        Date.parse(r.recorded_at as string) >
          Date.parse(d.checked_at as string) ||
        typeof r.state !== "string" ||
        !Object.hasOwn(baselineCopy, r.state) ||
        typeof r.currency !== "string" ||
        !/^[A-Z]{3}$/.test(r.currency) ||
        (r.reviewed_deals !== null &&
          (!Number.isInteger(r.reviewed_deals) ||
            (r.reviewed_deals as number) < 0 ||
            (r.reviewed_deals as number) > 10000)) ||
        (r.difference !== null &&
          (typeof r.difference !== "string" ||
            !/^-?\d{1,40}(?:\.\d{1,10})?$/.test(r.difference))) ||
        (r.reviewed_deals === null) !== (r.difference === null)
      )
        throw Error("Invalid historical review");
    });
  }
  return d as ReviewHistory;
}
