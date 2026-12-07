import { useEffect, useId, useState } from "react";
import { getJSON } from "./api";
import { parseLiveReadiness, type LiveReadiness } from "./live-readiness-api";

export function LiveReadinessPanel({
  refreshToken = 0,
}: {
  refreshToken?: number;
}) {
  const id = useId();
  const [data, setData] = useState<LiveReadiness | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    setData(null);
    setFailed(false);
    getJSON("/api/research/live-readiness", controller.signal)
      .then(parseLiveReadiness)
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
  const stop =
    data?.emergency_stop_engaged === true
      ? "Engaged"
      : data?.emergency_stop_engaged === false
        ? "Not engaged"
        : "Unknown";
  return (
    <section className="collection" aria-labelledby={id}>
      <div className="section-heading">
        <h2 id={id}>Live-readiness assessment</h2>
        <span>PHASE 11</span>
      </div>
      <p role="status">
        {failed
          ? "Live-readiness report unavailable. Live trading remains locked."
          : !data
            ? "Loading live-readiness…"
            : "Live trading is locked. This report is not authorization to enable it."}
      </p>
      {data && (
        <>
          <dl className="configuration">
            <div>
              <dt>Status</dt>
              <dd>{data.status.replaceAll("_", " ")}</dd>
            </div>
            <div>
              <dt>Command channel</dt>
              <dd>Not armed</dd>
            </div>
            <div>
              <dt>Emergency stop</dt>
              <dd>{stop}</dd>
            </div>
            <div>
              <dt>Empirical acceptance</dt>
              <dd>Blocked</dd>
            </div>
            <div>
              <dt>November 15–20 ticks</dt>
              <dd>
                {data.holdout?.completeness === "OPERATOR_SKIPPED"
                  ? "Skipped — not an accepted holdout"
                  : (data.holdout?.completeness ?? "Unavailable")}
              </dd>
            </div>
            <div>
              <dt>Outstanding defects</dt>
              <dd>{data.outstanding_defects.length}</dd>
            </div>
          </dl>
          <p>{data.note}</p>
        </>
      )}
    </section>
  );
}
