import { useEffect, useId, useState } from "react";
import { getJSON } from "./api";
import { parseExternalStack, type ExternalStack } from "./external-stack-api";

export function ExternalStackPanel({
  refreshToken = 0,
}: {
  refreshToken?: number;
}) {
  const id = useId();
  const [data, setData] = useState<ExternalStack | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    setData(null);
    setFailed(false);
    getJSON("/api/research/external-stack", controller.signal)
      .then(parseExternalStack)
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
        <h2 id={id}>External research adapters</h2>
        <span>CANNOT DISPATCH</span>
      </div>
      <p role="status">
        {failed
          ? "External-stack inspection unavailable. Adapters cannot dispatch."
          : !data
            ? "Probing OpenBB, GS Quant, local skills, and paper Alpaca…"
            : "These adapters cannot dispatch, arm, or unlock live trading."}
      </p>
      {data && (
        <dl className="configuration">
          <div>
            <dt>Inspection</dt>
            <dd>{data.status.replaceAll("_", " ")}</dd>
          </div>
          {(
            [
              ["OpenBB", data.libraries.openbb.status],
              ["GS Quant", data.libraries.gs_quant.status],
              ["Agent skills", data.libraries.agent_skills.status],
              ["Alpaca", data.libraries.alpaca.status],
            ] as const
          ).map(([label, status]) => (
            <div key={label}>
              <dt>{label}</dt>
              <dd>{status.replaceAll("_", " ")}</dd>
            </div>
          ))}
          <div>
            <dt>Alpaca orders</dt>
            <dd>Refused</dd>
          </div>
        </dl>
      )}
    </section>
  );
}
