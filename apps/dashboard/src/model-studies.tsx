import { useEffect, useId, useState } from "react";
import { getJSON } from "./api";
import { parseModelStudies, type ModelStudies } from "./model-studies-api";

export function ModelStudiesPanel({
  refreshToken = 0,
}: {
  refreshToken?: number;
}) {
  const id = useId();
  const [data, setData] = useState<ModelStudies | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    setData(null);
    setFailed(false);
    getJSON("/api/research/model-studies", controller.signal)
      .then(parseModelStudies)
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
        <h2 id={id}>Offline model studies</h2>
        <span>DRAFT</span>
      </div>
      <p role="status">
        {failed
          ? "Model-study inspection unavailable. Inference stays blocked."
          : !data
            ? "Inspecting stored model-study reservations…"
            : "Evaluated is not validated. Reports and P&L are not shown. Inference stays blocked."}
      </p>
      {data && (
        <dl className="configuration">
          <div>
            <dt>Inspection</dt>
            <dd>{data.status.replaceAll("_", " ")}</dd>
          </div>
          <div>
            <dt>Studies</dt>
            <dd>{data.study_count}</dd>
          </div>
          {data.studies.map((study) => (
            <div key={study.id}>
              <dt>Study {study.id}</dt>
              <dd>
                {study.study_state} · {study.validation_status} · inference
                blocked
              </dd>
            </div>
          ))}
        </dl>
      )}
    </section>
  );
}
