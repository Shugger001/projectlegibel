import { useEffect, useId, useState } from "react";
import { getJSON } from "./api";
import {
  parseSessionSelection,
  type SessionSelection,
} from "./session-selection-api";

export function SessionSelectionPanel({
  refreshToken = 0,
}: {
  refreshToken?: number;
}) {
  const id = useId();
  const [data, setData] = useState<SessionSelection | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    setData(null);
    setFailed(false);
    getJSON("/api/research/session-selection", controller.signal)
      .then(parseSessionSelection)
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
        <h2 id={id}>Stored session selection</h2>
        <span>NOT A BACKTEST</span>
      </div>
      <p role="status">
        {failed
          ? "Session-selection inspection unavailable. No performance ranking was applied."
          : !data
            ? "Inspecting stored session-selection records…"
            : "Jointly complete buckets are not tick coverage or a licensed session calendar."}
      </p>
      {data && (
        <dl className="configuration">
          <div>
            <dt>Inspection</dt>
            <dd>{data.status.replaceAll("_", " ")}</dd>
          </div>
          <div>
            <dt>Records</dt>
            <dd>{data.file_count}</dd>
          </div>
          {data.files.map((file) => (
            <div key={file.name}>
              <dt>{file.name}</dt>
              <dd>
                {file.jointly_complete_sessions} jointly complete ·{" "}
                {file.incomplete_sessions} incomplete · {file.session_count}{" "}
                listed
              </dd>
            </div>
          ))}
          <div>
            <dt>Backtest / live</dt>
            <dd>Not eligible</dd>
          </div>
        </dl>
      )}
    </section>
  );
}
