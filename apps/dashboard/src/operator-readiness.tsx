import { useEffect, useId, useState } from "react";
import { getJSON } from "./api";
import {
  parseOperatorReadiness,
  type OperatorReadiness,
} from "./operator-readiness-api";

export function OperatorReadinessPanel({
  refreshToken = 0,
}: {
  refreshToken?: number;
}) {
  const id = useId();
  const [data, setData] = useState<OperatorReadiness | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    setData(null);
    setFailed(false);
    getJSON("/api/research/operator-readiness", controller.signal)
      .then(parseOperatorReadiness)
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
  const telemetry = data?.session.observation_current
    ? "Current observation"
    : "Not current";
  return (
    <section className="collection" aria-labelledby={id}>
      <div className="section-heading">
        <h2 id={id}>Operator readiness</h2>
        <span>LIVE LOCKED</span>
      </div>
      <p role="status">
        {failed
          ? "Operator readiness unavailable. Live trading remains locked."
          : !data
            ? "Loading operator readiness…"
            : `Windows telemetry: ${telemetry}. Labels are not completion percentages.`}
      </p>
      {data && (
        <>
          <dl className="configuration">
            {data.sections.map((section) => (
              <div key={section.name}>
                <dt>{section.name.replaceAll("_", " ")}</dt>
                <dd>
                  {section.state.replaceAll("_", " ")}
                  {section.requires_operator ? " — operator action" : ""}
                </dd>
              </div>
            ))}
          </dl>
          <dl className="configuration">
            {data.sections.map((section) => (
              <div key={`${section.name}-next`}>
                <dt>{section.name.replaceAll("_", " ")} next</dt>
                <dd>{section.next_action}</dd>
              </div>
            ))}
          </dl>
        </>
      )}
    </section>
  );
}
