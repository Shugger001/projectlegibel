import { useEffect, useId, useState } from "react";
import { getJSON } from "./api";
import {
  parseHoldoutProtocols,
  type HoldoutProtocols,
} from "./holdout-protocols-api";

export function HoldoutProtocolsPanel({
  refreshToken = 0,
}: {
  refreshToken?: number;
}) {
  const id = useId();
  const [data, setData] = useState<HoldoutProtocols | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    setData(null);
    setFailed(false);
    getJSON("/api/research/holdout-protocols", controller.signal)
      .then(parseHoldoutProtocols)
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
        <h2 id={id}>November M5 holdout protocols</h2>
        <span>NOT ACCEPTED</span>
      </div>
      <p role="status">
        {failed
          ? "Protocol inspection unavailable. Result trades were not loaded."
          : !data
            ? "Inspecting frozen holdout protocols…"
            : "Frozen protocols are not accepted ticks, verified fills, or a backtest."}
      </p>
      {data && (
        <dl className="configuration">
          <div>
            <dt>Inspection</dt>
            <dd>{data.status.replaceAll("_", " ")}</dd>
          </div>
          <div>
            <dt>Protocols</dt>
            <dd>{data.file_count}</dd>
          </div>
          {data.files.map((file) => (
            <div key={file.name}>
              <dt>
                {file.symbol} {file.timeframe}
              </dt>
              <dd>
                {file.status.replaceAll("_", " ")} ·{" "}
                {file.holdout_status.replaceAll("_", " ")} · fills{" "}
                {file.actual_fill_status.replaceAll("_", " ")} ·{" "}
                {file.required_archive_count} listed archives
              </dd>
            </div>
          ))}
          <div>
            <dt>Result P&L</dt>
            <dd>Not loaded</dd>
          </div>
        </dl>
      )}
    </section>
  );
}
