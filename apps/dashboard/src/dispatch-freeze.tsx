import { useEffect, useId, useState } from "react";
import { getJSON } from "./api";
import {
  parseDispatchFreeze,
  type DispatchFreeze,
} from "./dispatch-freeze-api";

export function DispatchFreezePanel({
  refreshToken = 0,
}: {
  refreshToken?: number;
}) {
  const id = useId();
  const [data, setData] = useState<DispatchFreeze | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    setData(null);
    setFailed(false);
    getJSON("/api/research/dispatch-freeze", controller.signal)
      .then(parseDispatchFreeze)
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
        <h2 id={id}>Ambiguous dispatch freeze</h2>
        <span>NO RETRY</span>
      </div>
      <p role="status">
        {failed
          ? "Freeze report unavailable. Retry remains forbidden."
          : !data
            ? "Loading freeze state…"
            : data.status === "ENTRIES_FROZEN"
              ? "Unknown broker outcomes freeze new entries. No retry."
              : "No ambiguous intents recorded. Retry remains forbidden."}
      </p>
      {data && (
        <dl className="configuration">
          <div>
            <dt>Ambiguous intents</dt>
            <dd>{data.ambiguous_count}</dd>
          </div>
          <div>
            <dt>Unacked claimed sends</dt>
            <dd>{data.unacked_count}</dd>
          </div>
          <div>
            <dt>Latest frozen state</dt>
            <dd>
              {data.latest_state
                ? data.latest_state.replaceAll("_", " ")
                : "None"}
            </dd>
          </div>
          <div>
            <dt>Retry</dt>
            <dd>Forbidden</dd>
          </div>
          <div>
            <dt>Reconciliation</dt>
            <dd>Unverified</dd>
          </div>
        </dl>
      )}
    </section>
  );
}
