import { useEffect, useId, useState } from "react";
import { getJSON } from "./api";
import {
  parseConditionalReplays,
  type ConditionalReplays,
} from "./conditional-replays-api";

export function ConditionalReplaysPanel({
  refreshToken = 0,
}: {
  refreshToken?: number;
}) {
  const id = useId();
  const [data, setData] = useState<ConditionalReplays | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    setData(null);
    setFailed(false);
    getJSON("/api/research/conditional-replays", controller.signal)
      .then(parseConditionalReplays)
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
        <h2 id={id}>Conditional technical replays</h2>
        <span>NOT ACCEPTED</span>
      </div>
      <p role="status">
        {failed
          ? "Conditional-replay inspection unavailable. P&L was not loaded."
          : !data
            ? "Inspecting stored conditional-replay files…"
            : "Session decisions and P&L are not shown. Executed orders remain zero."}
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
                {file.symbol} · {file.candidate_count} candidates ·{" "}
                {file.executed_orders} executed orders
              </dd>
            </div>
          ))}
        </dl>
      )}
    </section>
  );
}
