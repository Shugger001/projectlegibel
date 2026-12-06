import { useEffect, useId, useState } from "react";
import { getJSON } from "./api";
import { parseRuntime, type RuntimeStatus } from "./runtime-api";
export function RuntimePanel() {
  const id = useId();
  const [data, setData] = useState<RuntimeStatus | null>(null);
  const [tick, setTick] = useState(Date.now());
  useEffect(() => {
    const controller = new AbortController();
    let active = false;
    const read = async () => {
      if (active || document.hidden) return;
      active = true;
      try {
        const next = parseRuntime(
          await getJSON("/api/runtime/status", controller.signal),
        );
        if (!controller.signal.aborted) {
          setData(next);
          setTick(Date.now());
        }
      } catch {
        if (!controller.signal.aborted) setData(null);
      } finally {
        active = false;
      }
    };
    void read();
    const timer = window.setInterval(() => {
      setTick(Date.now());
      void read();
    }, 5000);
    return () => {
      controller.abort();
      window.clearInterval(timer);
    };
  }, []);
  const current = data?.checked_at ? Date.parse(data.checked_at) : null;
  const stale = current !== null && (tick < current || tick - current > 15000);
  const labels: Record<string, string> = {
    api: "Local API",
    dashboard: "Dashboard",
    receiver: "Private bridge receiver",
  };
  return (
    <section className="collection" aria-labelledby={id}>
      <div className="section-heading">
        <h2 id={id}>Local service recovery</h2>
        <span>READ ONLY</span>
      </div>
      <p role="status">
        {!data || stale
          ? "Service supervision status unavailable"
          : data.phase === "RUNNING"
            ? "Local services are supervised and responding"
            : data.phase === "NOT_MANAGED"
              ? "Start Legibel with the local launcher to enable recovery"
              : `Local services need attention: ${data.phase.toLowerCase().replaceAll("_", " ")}`}
      </p>
      {data && !stale && (
        <dl className="configuration">
          {Object.entries(data.services).map(([name, s]) => (
            <div key={name}>
              <dt>{labels[name]}</dt>
              <dd>
                {s.state.toLowerCase().replaceAll("_", " ")} ·{" "}
                {s.listening ? "Listening" : "Listener unavailable"} ·
                Recoveries: {s.restarts}
              </dd>
            </div>
          ))}
        </dl>
      )}
      <p>
        Service recovery does not establish broker connectivity, fresh quotes or
        trading permission. Restart limits and occupied ports require review;
        saved evidence and the database are preserved.
      </p>
    </section>
  );
}
