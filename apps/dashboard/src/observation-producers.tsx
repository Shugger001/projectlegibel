import { useEffect, useId, useState } from "react";
import { getJSON } from "./api";
import {
  parseObservationProducers,
  type ObservationProducers,
} from "./observation-producers-api";

export function ObservationProducersPanel({
  refreshToken = 0,
}: {
  refreshToken?: number;
}) {
  const id = useId();
  const [data, setData] = useState<ObservationProducers | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    setData(null);
    setFailed(false);
    getJSON("/api/research/observation-producers", controller.signal)
      .then(parseObservationProducers)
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
        <h2 id={id}>Broker and calendar observation</h2>
        <span>INGEST ONLY</span>
      </div>
      <p role="status">
        {failed
          ? "Observation report unavailable. Write and dispatch remain unattempted."
          : !data
            ? "Loading observation producers…"
            : "Tailscale telemetry is read-only ingest. Orders are not sent."}
      </p>
      {data && (
        <dl className="configuration">
          <div>
            <dt>Ingest</dt>
            <dd>Telemetry only</dd>
          </div>
          <div>
            <dt>Write / dispatch</dt>
            <dd>Not attempted</dd>
          </div>
          <div>
            <dt>Broker inventory</dt>
            <dd>
              {data.broker.status.replaceAll("_", " ")} ·{" "}
              {data.broker.observation.replaceAll("_", " ")}
              {data.broker.last_received_at
                ? ` · last received ${new Date(data.broker.last_received_at).toLocaleString()}`
                : " · last received unavailable"}
            </dd>
          </div>
          <div>
            <dt>Calendar snapshot</dt>
            <dd>
              {data.calendar.status.replaceAll("_", " ")} ·{" "}
              {data.calendar.observation.replaceAll("_", " ")}
            </dd>
          </div>
        </dl>
      )}
    </section>
  );
}
