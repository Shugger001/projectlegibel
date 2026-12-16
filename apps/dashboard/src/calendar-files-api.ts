export type CalendarFiles = {
  status: string;
  file_count: number;
  files: {
    name: string;
    layout: string;
    row_count: number;
    attested: boolean;
  }[];
  fetch: "NOT_ATTEMPTED";
  import: "NOT_ATTEMPTED";
  execution_eligible: false;
  live_unlocked: false;
  dispatch: "NOT_ATTEMPTED";
};

function object(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== "object" || Array.isArray(value))
    throw Error("Invalid calendar-files response");
  return value as Record<string, unknown>;
}

export function parseCalendarFiles(value: unknown): CalendarFiles {
  const data = object(value);
  if (
    typeof data.status !== "string" ||
    typeof data.file_count !== "number" ||
    !Number.isInteger(data.file_count) ||
    (data.file_count as number) < 0 ||
    data.fetch !== "NOT_ATTEMPTED" ||
    data.import !== "NOT_ATTEMPTED" ||
    data.execution_eligible !== false ||
    data.live_unlocked !== false ||
    data.dispatch !== "NOT_ATTEMPTED" ||
    !Array.isArray(data.files) ||
    !data.files.every((item) => {
      const row = object(item);
      return (
        typeof row.name === "string" &&
        typeof row.layout === "string" &&
        typeof row.row_count === "number" &&
        Number.isInteger(row.row_count) &&
        (row.row_count as number) >= 0 &&
        typeof row.attested === "boolean"
      );
    })
  )
    throw Error("Invalid calendar-files response");
  return data as CalendarFiles;
}
