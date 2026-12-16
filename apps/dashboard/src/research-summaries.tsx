import { useEffect, useId, useState } from "react";
import { getJSON } from "./api";
import {
  parseResearchSummaries,
  type ResearchSummaries,
} from "./research-summaries-api";

export function ResearchSummariesPanel({
  refreshToken = 0,
}: {
  refreshToken?: number;
}) {
  const id = useId();
  const [data, setData] = useState<ResearchSummaries | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    setData(null);
    setFailed(false);
    getJSON("/api/research/research-summaries", controller.signal)
      .then(parseResearchSummaries)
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
        <h2 id={id}>Paired research summaries</h2>
        <span>UNVERIFIED</span>
      </div>
      <p role="status">
        {failed
          ? "Summary inspection unavailable. No import or backtest was run."
          : !data
            ? "Inspecting stored research summaries…"
            : "Empty intervals are omitted. That is not session coverage or a backtest."}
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
              <dt>
                {file.symbol || file.name} {file.timeframe}
              </dt>
              <dd>
                {file.status.replaceAll("_", " ")} · {file.candle_count} candles
                · {file.source_ticks} ticks · {file.gap_count} gaps · session
                unverified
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
