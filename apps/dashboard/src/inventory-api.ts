export type InventoryStatus = {
  state: "UNAVAILABLE" | "STALE" | "EVIDENCE_AVAILABLE";
  reconciliation: "UNVERIFIED";
  execution_eligible: false;
  received_at: string | null;
  window_start: string | null;
  window_end: string | null;
  active_order_count: number | null;
  history_order_count: number | null;
  deal_count: number | null;
  position_count: number | null;
  unmatched_order_references: number | null;
};
export function parseInventory(value: unknown): InventoryStatus {
  if (!value || typeof value !== "object" || Array.isArray(value))
    throw Error("Invalid inventory status");
  const d = value as Record<string, unknown>;
  const stamp = (v: unknown) =>
    typeof v === "string" &&
    /(?:Z|\+00:00)$/.test(v) &&
    Number.isFinite(Date.parse(v));
  const counts = [
    "active_order_count",
    "history_order_count",
    "deal_count",
    "position_count",
    "unmatched_order_references",
  ];
  if (
    !["UNAVAILABLE", "STALE", "EVIDENCE_AVAILABLE"].includes(
      d.state as string,
    ) ||
    d.reconciliation !== "UNVERIFIED" ||
    d.execution_eligible !== false ||
    !(d.received_at === null || stamp(d.received_at))
  )
    throw Error("Invalid inventory status");
  if (d.state === "EVIDENCE_AVAILABLE") {
    if (
      !stamp(d.received_at) ||
      !stamp(d.window_start) ||
      !stamp(d.window_end) ||
      !counts.every(
        (k) =>
          Number.isInteger(d[k]) &&
          (d[k] as number) >= 0 &&
          (d[k] as number) <= 2000,
      ) ||
      (d.active_order_count as number) > 1000 ||
      (d.position_count as number) > 1000 ||
      (d.unmatched_order_references as number) > (d.deal_count as number) ||
      Date.parse(d.window_start as string) >=
        Date.parse(d.window_end as string) ||
      Date.parse(d.window_end as string) >
        Date.parse(d.received_at as string) ||
      Date.parse(d.window_end as string) -
        Date.parse(d.window_start as string) >
        86400000
    )
      throw Error("Invalid inventory evidence");
  } else if (
    !counts.every((k) => d[k] === null) ||
    d.window_start !== null ||
    d.window_end !== null
  )
    throw Error("Unavailable history is not zero history");
  return d as InventoryStatus;
}
