import { useEffect, useId, useState } from "react";
import { getJSON } from "./api";
import { parseBrokerExports, type BrokerExports } from "./broker-exports-api";

export function BrokerExportsPanel({
  refreshToken = 0,
}: {
  refreshToken?: number;
}) {
  const id = useId();
  const [data, setData] = useState<BrokerExports | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    setData(null);
    setFailed(false);
    getJSON("/api/research/broker-exports", controller.signal)
      .then(parseBrokerExports)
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
        <h2 id={id}>Stored broker history exports</h2>
        <span>NO IMPORT</span>
      </div>
      <p role="status">
        {failed
          ? "Export inspection unavailable. No import or backtest was run."
          : !data
            ? "Inspecting stored broker export archives…"
            : "Authenticated review is not licensed rights or a backtest."}
      </p>
      {data && (
        <dl className="configuration">
          <div>
            <dt>Inspection</dt>
            <dd>{data.status.replaceAll("_", " ")}</dd>
          </div>
          <div>
            <dt>Archives</dt>
            <dd>{data.file_count}</dd>
          </div>
          {data.files.map((file) => (
            <div key={file.name}>
              <dt>{file.name}</dt>
              <dd>
                {file.status.replaceAll("_", " ")} · {file.symbol_count} symbols
                · {file.rows} rows · rights unverified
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
