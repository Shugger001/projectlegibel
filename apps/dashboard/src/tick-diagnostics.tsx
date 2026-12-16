import { useEffect, useId, useState } from "react";
import { getJSON } from "./api";
import {
  parseTickDiagnostics,
  type TickDiagnostics,
} from "./tick-diagnostics-api";

export function TickDiagnosticsPanel({
  refreshToken = 0,
}: {
  refreshToken?: number;
}) {
  const id = useId();
  const [data, setData] = useState<TickDiagnostics | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    setData(null);
    setFailed(false);
    getJSON("/api/research/tick-diagnostics", controller.signal)
      .then(parseTickDiagnostics)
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
        <h2 id={id}>Stored tick diagnostics</h2>
        <span>REVIEW REQUIRED</span>
      </div>
      <p role="status">
        {failed
          ? "Tick diagnostic inspection unavailable. No import or backtest was run."
          : !data
            ? "Inspecting stored tick diagnostics…"
            : "Staged tick review is not session coverage or a licensed dataset."}
      </p>
      {data && (
        <dl className="configuration">
          <div>
            <dt>Inspection</dt>
            <dd>{data.status.replaceAll("_", " ")}</dd>
          </div>
          <div>
            <dt>Sidecars</dt>
            <dd>{data.file_count}</dd>
          </div>
          {data.files.map((file) => (
            <div key={file.name}>
              <dt>{file.symbol || file.name}</dt>
              <dd>
                {file.status.replaceAll("_", " ")} · {file.rows} rows ·{" "}
                {file.conflicting_timestamp_groups} conflicting timestamps ·
                session unverified
              </dd>
            </div>
          ))}
          <div>
            <dt>Import / backtest</dt>
            <dd>Not eligible</dd>
          </div>
        </dl>
      )}
    </section>
  );
}
