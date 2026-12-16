import { useEffect, useId, useState } from "react";
import { getJSON } from "./api";
import {
  parseHoldoutArchives,
  type HoldoutArchives,
} from "./holdout-archives-api";

export function HoldoutArchivesPanel({
  refreshToken = 0,
}: {
  refreshToken?: number;
}) {
  const id = useId();
  const [data, setData] = useState<HoldoutArchives | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    setData(null);
    setFailed(false);
    getJSON("/api/research/holdout-archives", controller.signal)
      .then(parseHoldoutArchives)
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
        <h2 id={id}>November 15–20 holdout archives</h2>
        <span>NOT ACCEPTED</span>
      </div>
      <p role="status">
        {failed
          ? "Holdout inspection unavailable. Empirical acceptance remains blocked."
          : !data
            ? "Loading holdout archive status…"
            : data.skipped
              ? "Operator skipped these ZIP files. That is not an accepted holdout."
              : "File presence is not licensed rights or empirical acceptance."}
      </p>
      {data && (
        <dl className="configuration">
          <div>
            <dt>Completeness</dt>
            <dd>{data.completeness.replaceAll("_", " ")}</dd>
          </div>
          <div>
            <dt>Symbol</dt>
            <dd>{data.symbol}</dd>
          </div>
          <div>
            <dt>Required daily archives</dt>
            <dd>
              {data.required_count} listed · {data.missing_count} missing
            </dd>
          </div>
          <div>
            <dt>Session schedule</dt>
            <dd>Unverified</dd>
          </div>
          <div>
            <dt>Backtest / import</dt>
            <dd>Not eligible</dd>
          </div>
          {data.skip_reason && (
            <div>
              <dt>Skip reason</dt>
              <dd>{data.skip_reason}</dd>
            </div>
          )}
        </dl>
      )}
    </section>
  );
}
