import { useEffect, useId, useState } from "react";
import { getJSON } from "./api";
import {
  parseEvidenceNeeded,
  type EvidenceNeeded,
} from "./evidence-needed-api";

export function EvidenceNeededPanel({
  refreshToken = 0,
}: {
  refreshToken?: number;
}) {
  const id = useId();
  const [data, setData] = useState<EvidenceNeeded | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    setData(null);
    setFailed(false);
    getJSON("/api/research/evidence-needed", controller.signal)
      .then(parseEvidenceNeeded)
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
        <h2 id={id}>Historical evidence still required</h2>
        <span>MISSING</span>
      </div>
      <p role="status">
        {failed
          ? "Evidence-needed inspection unavailable. Fields remain missing."
          : !data
            ? "Inspecting stored evidence-needed records…"
            : "Current help pages are not historical contract, cost, or session proof."}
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
                {file.status.replaceAll("_", " ")} · {file.symbol_count} symbols
                · {file.missing_count} missing fields · pages not historical
                proof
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
