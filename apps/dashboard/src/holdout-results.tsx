import { useEffect, useId, useState } from "react";
import { getJSON } from "./api";
import {
  parseHoldoutResults,
  type HoldoutResults,
} from "./holdout-results-api";

export function HoldoutResultsPanel({
  refreshToken = 0,
}: {
  refreshToken?: number;
}) {
  const id = useId();
  const [data, setData] = useState<HoldoutResults | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    setData(null);
    setFailed(false);
    getJSON("/api/research/holdout-results", controller.signal)
      .then(parseHoldoutResults)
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
        <h2 id={id}>November M5 holdout results</h2>
        <span>NOT ACCEPTED</span>
      </div>
      <p role="status">
        {failed
          ? "Holdout-result inspection unavailable. P&L was not loaded."
          : !data
            ? "Inspecting stored holdout-result files…"
            : "P&L and trade lists are not shown. Fills remain unverified."}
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
                {file.status.replaceAll("_", " ")} · {file.session_count}{" "}
                sessions · {file.scenario_count} scenarios ·{" "}
                {file.source_tick_count.toLocaleString()} source ticks · fills
                unverified
              </dd>
            </div>
          ))}
          <div>
            <dt>P&L</dt>
            <dd>Not returned</dd>
          </div>
        </dl>
      )}
    </section>
  );
}
