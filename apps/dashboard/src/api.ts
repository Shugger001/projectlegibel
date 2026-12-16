export type Value =
  string | number | boolean | null | Value[] | { [key: string]: Value };
export type RecordRow = Record<string, Value>;
export type RecordPage = {
  records: RecordRow[];
  total: number;
  next_before: number | null;
};
export type Health = {
  status: string;
  database: string;
  mode: string;
  checked_at: string;
  trading_eligible: false;
  bridge: string;
  calendar: string;
  restrictions: string[];
};
export type DashboardView = {
  view: string;
  checked_at: string;
  collections: Record<string, RecordPage>;
  configuration: Record<string, string>;
  trading_eligible: false;
};

function object(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== "object" || Array.isArray(value))
    throw Error("Invalid server response");
  return value as Record<string, unknown>;
}
export function parseHealth(value: unknown): Health {
  const data = object(value);
  for (const key of [
    "status",
    "database",
    "mode",
    "checked_at",
    "bridge",
    "calendar",
  ]) {
    if (typeof data[key] !== "string") throw Error("Invalid status response");
  }
  if (
    data.trading_eligible !== false ||
    !Array.isArray(data.restrictions) ||
    !data.restrictions.every((v) => typeof v === "string")
  )
    throw Error("Invalid status response");
  return data as Health;
}
export function parsePage(value: unknown): RecordPage {
  const data = object(value);
  if (
    !Array.isArray(data.records) ||
    !data.records.every(
      (v) => v && typeof v === "object" && !Array.isArray(v),
    ) ||
    !Number.isInteger(data.total) ||
    (data.total as number) < 0 ||
    (data.next_before !== null &&
      (!Number.isInteger(data.next_before) || (data.next_before as number) < 1))
  )
    throw Error("Invalid records response");
  return data as RecordPage;
}
export function parseView(value: unknown): DashboardView {
  const data = object(value);
  if (
    typeof data.view !== "string" ||
    typeof data.checked_at !== "string" ||
    data.trading_eligible !== false
  )
    throw Error("Invalid dashboard response");
  Object.values(object(data.collections)).forEach(parsePage);
  if (
    !Object.values(object(data.configuration)).every(
      (v) => typeof v === "string",
    )
  )
    throw Error("Invalid configuration response");
  return data as DashboardView;
}
export async function getJSON(
  url: string,
  signal: AbortSignal,
  allowUnavailable = false,
): Promise<unknown> {
  const response = await fetch(url, {
    signal: AbortSignal.any([signal, AbortSignal.timeout(8000)]),
    cache: "no-store",
  });
  if (!response.ok && !(allowUnavailable && response.status === 503))
    throw Error("Data unavailable");
  return response.json();
}
export async function postJSON(
  url: string,
  body: unknown,
  signal: AbortSignal,
): Promise<unknown> {
  const response = await fetch(url, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(body),
    signal: AbortSignal.any([signal, AbortSignal.timeout(8000)]),
    cache: "no-store",
  });
  if (!response.ok) throw Error("Data unavailable");
  return response.json();
}
export function display(value: Value | undefined, field: string): string {
  if (value === null || value === undefined) return "Unavailable";
  if (typeof value === "boolean") return value ? "Yes" : "No";
  if (Array.isArray(value))
    return value.map((v) => String(v)).join(" · ") || "None recorded";
  if (typeof value === "object")
    return Object.entries(value)
      .map(([key, v]) => `${key.replaceAll("_", " ")}: ${String(v)}`)
      .join(" · ");
  if (
    (field.endsWith("_at") ||
      field === "valid_until" ||
      field === "period_start" ||
      field === "period_end") &&
    typeof value === "string"
  ) {
    const date = new Date(value);
    return Number.isNaN(date.valueOf())
      ? "Invalid timestamp"
      : date.toLocaleString();
  }
  return String(value);
}
