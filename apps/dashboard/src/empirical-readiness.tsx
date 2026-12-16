import { useEffect, useId, useState } from "react";
import { getJSON } from "./api";
import {
  parseEmpiricalReadiness,
  type EmpiricalReadiness,
} from "./live-readiness-api";

function label(key: string): string {
  return key.replaceAll("_", " ");
}

function stateCopy(value: string): string {
  if (value === "PRESENT_UNREVIEWED") return "Owner marker — not accepted";
  if (value === "UNVERIFIED") return "Unverified";
  if (value === "REJECTED") return "Rejected — not accepted";
  return "Missing";
}

export function EmpiricalReadinessPanel({
  refreshToken = 0,
}: {
  refreshToken?: number;
}) {
  const id = useId();
  const [data, setData] = useState<EmpiricalReadiness | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    setData(null);
    setFailed(false);
    getJSON("/api/research/empirical-readiness", controller.signal)
      .then(parseEmpiricalReadiness)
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
        <h2 id={id}>Empirical acceptance checklist</h2>
        <span>BLOCKED</span>
      </div>
      <p role="status">
        {failed
          ? "Empirical checklist unavailable. Acceptance remains blocked."
          : !data
            ? "Loading empirical checklist…"
            : "Software checks are not licensed evidence. Acceptance remains blocked."}
      </p>
      {data && (
        <dl className="configuration">
          {Object.entries(data.requirements).map(([key, value]) => (
            <div key={key}>
              <dt>{label(key)}</dt>
              <dd>{stateCopy(value)}</dd>
            </div>
          ))}
        </dl>
      )}
    </section>
  );
}
