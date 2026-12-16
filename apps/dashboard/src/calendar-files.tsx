import { useEffect, useId, useState } from "react";
import { getJSON } from "./api";
import { parseCalendarFiles, type CalendarFiles } from "./calendar-files-api";

export function CalendarFilesPanel({
  refreshToken = 0,
}: {
  refreshToken?: number;
}) {
  const id = useId();
  const [data, setData] = useState<CalendarFiles | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    setData(null);
    setFailed(false);
    getJSON("/api/research/calendar-files", controller.signal)
      .then(parseCalendarFiles)
      .then((report) => {
        if (!controller.signal.aborted) {
          setData(report);
          setFailed(false);
        }
      })
      .catch(() => {
        if (!controller.signal.aborted) {
          setData(null);
          setFailed(true);
        }
      });
    return () => controller.abort();
  }, [refreshToken]);
  return (
    <section className="collection" aria-labelledby={id}>
      <div className="section-heading">
        <h2 id={id}>Stored calendar files</h2>
        <span>NO FETCH</span>
      </div>
      <p role="status">
        {failed
          ? "Calendar file inspection unavailable. No feed was fetched."
          : !data
            ? "Inspecting stored calendar files…"
            : data.status === "UNAUTHORIZED_LAYOUT"
              ? "A stored dump is not an authorized snapshot. No feed was fetched or imported."
              : "Stored files are not a live calendar feed or trading clearance."}
      </p>
      {data && (
        <dl className="configuration">
          <div>
            <dt>Inspection</dt>
            <dd>{data.status.replaceAll("_", " ")}</dd>
          </div>
          <div>
            <dt>Files</dt>
            <dd>{data.file_count}</dd>
          </div>
          {data.files.map((file) => (
            <div key={file.name}>
              <dt>{file.name}</dt>
              <dd>
                {file.layout.replaceAll("_", " ")} · {file.row_count} rows ·{" "}
                {file.attested ? "Attested — still ineligible" : "Not attested"}
              </dd>
            </div>
          ))}
          <div>
            <dt>Fetch / import</dt>
            <dd>Not attempted</dd>
          </div>
        </dl>
      )}
    </section>
  );
}
