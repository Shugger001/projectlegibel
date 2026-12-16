import { useEffect, useId, useState } from "react";
import { getJSON } from "./api";
import { parseIntentLedger, type IntentLedger } from "./live-readiness-api";

export function IntentLedgerPanel({
  refreshToken = 0,
}: {
  refreshToken?: number;
}) {
  const id = useId();
  const [data, setData] = useState<IntentLedger | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    setData(null);
    setFailed(false);
    getJSON("/api/research/intent-ledger", controller.signal)
      .then(parseIntentLedger)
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
  const latest = data?.latest;
  return (
    <section className="collection" aria-labelledby={id}>
      <div className="section-heading">
        <h2 id={id}>Execution intent ledger</h2>
        <span>UNARMED</span>
      </div>
      <p role="status">
        {failed
          ? "Intent ledger unavailable. No order was sent."
          : !data
            ? "Loading stored intents…"
            : "Stored intents are not broker orders. Dispatch remains unarmed."}
      </p>
      {data && (
        <dl className="configuration">
          <div>
            <dt>Records</dt>
            <dd>{data.count}</dd>
          </div>
          <div>
            <dt>Latest state</dt>
            <dd>
              {latest ? latest.state.replaceAll("_", " ") : "None recorded"}
            </dd>
          </div>
          <div>
            <dt>Command</dt>
            <dd>{latest?.command_id ?? "None"}</dd>
          </div>
          <div>
            <dt>Symbol</dt>
            <dd>{latest?.symbol ?? "None"}</dd>
          </div>
          <div>
            <dt>Recorded mode</dt>
            <dd>{latest?.mode ?? "None"}</dd>
          </div>
          <div>
            <dt>Dispatch</dt>
            <dd>Not attempted</dd>
          </div>
        </dl>
      )}
    </section>
  );
}
