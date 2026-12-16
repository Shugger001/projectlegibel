import { useEffect, useId, useState } from "react";
import { getJSON } from "./api";
import { parseQuoteAudits, type QuoteAudits } from "./quote-audits-api";

export function QuoteAuditsPanel({
  refreshToken = 0,
}: {
  refreshToken?: number;
}) {
  const id = useId();
  const [data, setData] = useState<QuoteAudits | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    setData(null);
    setFailed(false);
    getJSON("/api/research/quote-audits", controller.signal)
      .then(parseQuoteAudits)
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
        <h2 id={id}>Conditional quote audits</h2>
        <span>UNVERIFIED</span>
      </div>
      <p role="status">
        {failed
          ? "Quote-audit inspection unavailable. Fills remain unverified."
          : !data
            ? "Inspecting stored quote audits…"
            : "Conditional quote counts are not broker orders. P&L is not shown."}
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
              <dt>{file.kind.replaceAll("_", " ")}</dt>
              <dd>
                {file.count_total} recorded outcomes · {file.actual_orders}{" "}
                actual orders · fills unverified
              </dd>
            </div>
          ))}
          <div>
            <dt>Reconciliation</dt>
            <dd>Unverified</dd>
          </div>
        </dl>
      )}
    </section>
  );
}
