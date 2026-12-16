import { useEffect, useId, useState } from "react";
import { getJSON } from "./api";
import {
  parseReplayPreflight,
  type ReplayPreflight,
} from "./replay-preflight-api";

export function ReplayPreflightPanel({
  refreshToken = 0,
}: {
  refreshToken?: number;
}) {
  const id = useId();
  const [data, setData] = useState<ReplayPreflight | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    setData(null);
    setFailed(false);
    getJSON("/api/research/replay-preflight", controller.signal)
      .then(parseReplayPreflight)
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
        <h2 id={id}>Stored replay preflight</h2>
        <span>UNVERIFIED</span>
      </div>
      <p role="status">
        {failed
          ? "Preflight inspection unavailable. Availability remains unverified."
          : !data
            ? "Inspecting stored replay-preflight records…"
            : "Missing candle-close availability is not a live feed. Off-grid tails are not a rounding policy."}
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
                {file.symbol_count} symbols · {file.session_count} sessions ·{" "}
                {file.candles_missing_availability} missing availability ·{" "}
                {file.candles_with_off_grid_prices} off-grid candles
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
