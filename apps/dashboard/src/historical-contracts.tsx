import { useEffect, useId, useState } from "react";
import { getJSON } from "./api";
import {
  parseHistoricalContracts,
  type HistoricalContracts,
} from "./historical-contracts-api";

export function HistoricalContractsPanel({
  refreshToken = 0,
}: {
  refreshToken?: number;
}) {
  const id = useId();
  const [data, setData] = useState<HistoricalContracts | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    setData(null);
    setFailed(false);
    getJSON("/api/research/historical-contracts", controller.signal)
      .then(parseHistoricalContracts)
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
        <h2 id={id}>Historical contracts</h2>
        <span>UNCONFIRMED</span>
      </div>
      <p role="status">
        {failed
          ? "Historical-contract inspection unavailable. P&L was not loaded."
          : !data
            ? "Inspecting filed statements and screenshots…"
            : "Specs stay unconfirmed. Statement P&L is not shown."}
      </p>
      {data && (
        <dl className="configuration">
          <div>
            <dt>Inspection</dt>
            <dd>{data.status.replaceAll("_", " ")}</dd>
          </div>
          <div>
            <dt>Statements / screenshots</dt>
            <dd>
              {data.statement_count} / {data.image_count}
            </dd>
          </div>
          {data.files.map((file) => (
            <div key={file.name}>
              <dt>{file.name}</dt>
              <dd>
                {file.kind} · EURUSD closed {file.eurusd_closed_trades}
                {file.covers_october_month ? " · October month" : ""}
                {file.covers_november_holdout ? " · November calendar" : ""}
              </dd>
            </div>
          ))}
          <div>
            <dt>Specs / P&L</dt>
            <dd>Unconfirmed / not returned</dd>
          </div>
        </dl>
      )}
    </section>
  );
}
