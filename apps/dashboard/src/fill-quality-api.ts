export type FillQuality = {
  status: string;
  quality_status: string;
  fill_count: number;
  lineage: string;
  inventory: string;
  reason_codes: string[];
  reconciliation: "UNVERIFIED";
  execution_eligible: false;
  live_unlocked: false;
  dispatch: "NOT_ATTEMPTED";
};

function object(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== "object" || Array.isArray(value))
    throw Error("Invalid fill-quality response");
  return value as Record<string, unknown>;
}

export function parseFillQuality(value: unknown): FillQuality {
  const data = object(value);
  if (
    typeof data.status !== "string" ||
    typeof data.quality_status !== "string" ||
    typeof data.lineage !== "string" ||
    typeof data.inventory !== "string" ||
    typeof data.fill_count !== "number" ||
    !Number.isInteger(data.fill_count) ||
    (data.fill_count as number) < 0 ||
    data.reconciliation !== "UNVERIFIED" ||
    data.execution_eligible !== false ||
    data.live_unlocked !== false ||
    data.dispatch !== "NOT_ATTEMPTED" ||
    !Array.isArray(data.reason_codes) ||
    !data.reason_codes.every((item) => typeof item === "string")
  )
    throw Error("Invalid fill-quality response");
  return data as FillQuality;
}
