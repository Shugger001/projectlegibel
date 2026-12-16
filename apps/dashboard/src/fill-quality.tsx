import { useEffect, useId, useState } from "react";
import { getJSON } from "./api";
import { parseFillQuality, type FillQuality } from "./fill-quality-api";

export function FillQualityPanel({
  refreshToken = 0,
}: {
  refreshToken?: number;
}) {
  const id = useId();
  const [data, setData] = useState<FillQuality | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    setData(null);
    setFailed(false);
    getJSON("/api/research/fill-quality", controller.signal)
      .then(parseFillQuality)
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
        <h2 id={id}>Fill quality and lineage</h2>
        <span>UNVERIFIED</span>
      </div>
      <p role="status">
        {failed
          ? "Fill review unavailable. Reconciliation remains unverified."
          : !data
            ? "Loading stored fill review…"
            : "Matched tickets are not reconciliation approval or trading permission."}
      </p>
      {data && (
        <dl className="configuration">
          <div>
            <dt>Stored export</dt>
            <dd>{data.status.replaceAll("_", " ")}</dd>
          </div>
          <div>
            <dt>Quote quality</dt>
            <dd>{data.quality_status.replaceAll("_", " ")}</dd>
          </div>
          <div>
            <dt>Fills compared</dt>
            <dd>{data.fill_count}</dd>
          </div>
          <div>
            <dt>Lineage</dt>
            <dd>{data.lineage.replaceAll("_", " ")}</dd>
          </div>
          <div>
            <dt>Inventory overlap</dt>
            <dd>{data.inventory.replaceAll("_", " ")}</dd>
          </div>
          <div>
            <dt>Reconciliation</dt>
            <dd>Unverified</dd>
          </div>
          <div>
            <dt>Reasons</dt>
            <dd>
              {data.reason_codes.length
                ? data.reason_codes.join(" · ")
                : "None recorded"}
            </dd>
          </div>
        </dl>
      )}
    </section>
  );
}
