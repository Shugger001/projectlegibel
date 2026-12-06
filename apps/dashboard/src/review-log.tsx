import { useEffect, useId, useState } from "react";
import { getJSON } from "./api";
import { baselineCopy } from "./baseline-api";
import { parseReviewHistory, type ReviewHistory } from "./review-log-api";
export function ReviewLogPanel() {
  const id = useId();
  const [data, setData] = useState<ReviewHistory | null>(null);
  useEffect(() => {
    const controller = new AbortController();
    let active = false;
    const read = async () => {
      if (active || document.hidden) return;
      active = true;
      try {
        const next = parseReviewHistory(
          await getJSON("/api/bridge/reviews", controller.signal),
        );
        if (!controller.signal.aborted) setData(next);
      } catch {
        if (!controller.signal.aborted) setData(null);
      } finally {
        active = false;
      }
    };
    void read();
    const timer = window.setInterval(() => {
      void read();
    }, 30000);
    const visible = () => {
      void read();
    };
    document.addEventListener("visibilitychange", visible);
    return () => {
      controller.abort();
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", visible);
    };
  }, []);
  const verified = data?.state === "VERIFIED_LOG" ? data : null;
  return (
    <section className="collection" aria-labelledby={id}>
      <div className="section-heading">
        <h2 id={id}>Reconciliation review history</h2>
        <span>HISTORICAL · UNVERIFIED</span>
      </div>
      <p role="status">
        {verified
          ? "Stored review history verified"
          : data?.state === "NOT_STARTED"
            ? "No review has been recorded yet"
            : "Review history is unavailable or could not be verified"}
      </p>
      <p>
        Saved assessments describe their recorded observation, not the account's
        current state. No record authorizes trading.
      </p>
      {verified?.archive_required && (
        <p role="alert">
          Review history needs archiving before more entries can be stored.
        </p>
      )}
      {verified && (
        <p>
          Latest {verified.records.length} of {verified.total} stored reviews.
        </p>
      )}
      {verified && verified.records.length > 0 && (
        <div
          className="table-scroll"
          tabIndex={0}
          role="region"
          aria-label="Historical reconciliation reviews"
        >
          <table>
            <caption className="sr-only">
              Saved reconciliation assessments, newest first
            </caption>
            <thead>
              <tr>
                <th scope="col">Recorded</th>
                <th scope="col">Assessment</th>
                <th scope="col">Reviewed deals</th>
                <th scope="col">Balance difference</th>
              </tr>
            </thead>
            <tbody>
              {verified.records.map((r) => (
                <tr key={r.sequence}>
                  <td>
                    <time dateTime={r.recorded_at}>
                      {new Date(r.recorded_at).toLocaleString()}
                    </time>
                  </td>
                  <td>{baselineCopy[r.state]}</td>
                  <td>{r.reviewed_deals ?? "Not calculated"}</td>
                  <td>
                    {r.difference === null
                      ? "Not calculated"
                      : `${r.difference} ${r.currency}`}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
