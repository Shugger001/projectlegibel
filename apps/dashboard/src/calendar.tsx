import { useEffect, useId, useState } from "react";
import { getJSON } from "./api";
import {
  parseCalendarStatus,
  parseNewsAssessment,
  statusCopy,
  newsReason,
  type CalendarStatus,
  type NewsAssessment,
} from "./calendar-api";
const pairs = [
  { label: "EUR / USD", base: "EUR", quote: "USD" },
  { label: "GBP / USD", base: "GBP", quote: "USD" },
  { label: "USD / JPY", base: "USD", quote: "JPY" },
];
export function CalendarStatusPanel({
  refreshToken,
  compact = false,
}: {
  refreshToken: number;
  compact?: boolean;
}) {
  const id = useId();
  const [pairIndex, setPairIndex] = useState(0);
  const [revision, setRevision] = useState(0);
  const [data, setData] = useState<{
    key: string;
    status: CalendarStatus;
    assessment: NewsAssessment;
  } | null>(null);
  const [errorKey, setErrorKey] = useState<string | null>(null);
  const pair = pairs[pairIndex];
  const requestKey = `${pairIndex}:${refreshToken}:${revision}`;
  useEffect(() => {
    const interval = window.setInterval(() => {
      if (!document.hidden) setRevision((value) => value + 1);
    }, 30_000);
    const visible = () => {
      if (!document.hidden) setRevision((value) => value + 1);
    };
    document.addEventListener("visibilitychange", visible);
    return () => {
      window.clearInterval(interval);
      document.removeEventListener("visibilitychange", visible);
    };
  }, []);
  useEffect(() => {
    const controller = new AbortController();
    void Promise.all([
      getJSON("/api/calendar/status", controller.signal).then(
        parseCalendarStatus,
      ),
      getJSON(
        `/api/calendar/assessment?base=${pair.base}&quote=${pair.quote}`,
        controller.signal,
      ).then(parseNewsAssessment),
    ])
      .then(([status, assessment]) => {
        if (
          status.source !== "manual_calendar" ||
          !assessment.currencies.includes(pair.base) ||
          !assessment.currencies.includes(pair.quote)
        )
          throw Error("Calendar response scope mismatch");
        if (
          status.status !== "AVAILABLE_MANUAL_SNAPSHOT" &&
          !assessment.restricted
        )
          throw Error("Unverified calendar cannot clear entries");
        if (!controller.signal.aborted)
          setData({ key: requestKey, status, assessment });
      })
      .catch(() => {
        if (!controller.signal.aborted) setErrorKey(requestKey);
      });
    return () => controller.abort();
  }, [requestKey, pair.base, pair.quote]);
  const current = data?.key === requestKey ? data : null;
  const failed = errorKey === requestKey;
  const pending = !current && !failed;
  const seconds = (value: number) =>
    value % 60 === 0 ? `${value / 60} min` : `${value} sec`;
  return (
    <section
      className="collection"
      aria-labelledby={`${id}-heading`}
      aria-busy={pending}
    >
      <div className="section-heading">
        <h2 id={`${id}-heading`} className="text-balance">
          Calendar safety
        </h2>
        <span>MANUAL SNAPSHOT</span>
      </div>
      {!compact && (
        <div className="inspector-controls">
          <label htmlFor={`${id}-pair`}>
            Pair to check
            <select
              id={`${id}-pair`}
              value={pairIndex}
              onChange={(event) => setPairIndex(Number(event.target.value))}
            >
              {pairs.map((choice, index) => (
                <option key={choice.label} value={index}>
                  {choice.label}
                </option>
              ))}
            </select>
          </label>
          <button
            type="button"
            onClick={() => setRevision((value) => value + 1)}
            disabled={pending}
          >
            Check again
          </button>
        </div>
      )}
      <div className="notice" aria-live="polite">
        <strong>
          {failed
            ? "Calendar check unavailable — new entries blocked"
            : pending
              ? "Checking calendar restrictions…"
              : current?.assessment.restricted
                ? `New entries blocked · ${pair.label}`
                : `Calendar window clear · ${pair.label}`}
        </strong>
        {failed && (
          <p role="alert" className="text-pretty">
            The calendar service did not return a verified response. Check the
            connection and try again.
          </p>
        )}
        {current && (
          <>
            <p className="text-pretty">
              <strong>{statusCopy[current.status.status].title}</strong> ·{" "}
              {statusCopy[current.status.status].detail}
            </p>
            <ul>
              {current.assessment.reason_codes.map((reason) => (
                <li key={reason}>{newsReason(reason)}</li>
              ))}
            </ul>
          </>
        )}
        <p className="text-pretty">
          News checks do not authorize trading or close existing positions.
        </p>
      </div>
      {current && !compact && (
        <dl className="configuration">
          <div>
            <dt>Snapshot retrieved</dt>
            <dd className="tabular-nums">
              {current.status.retrieved_at
                ? new Date(current.status.retrieved_at).toLocaleString()
                : "Unavailable"}
            </dd>
          </div>
          <div>
            <dt>Event revisions</dt>
            <dd className="tabular-nums">
              {current.status.event_count ?? "Unavailable"}
            </dd>
          </div>
          <div>
            <dt>Restriction windows</dt>
            <dd className="tabular-nums">
              {seconds(current.assessment.policy.pre_seconds)} before ·{" "}
              {seconds(current.assessment.policy.post_seconds)} after
            </dd>
          </div>
          <div>
            <dt>Latest import</dt>
            <dd className="tabular-nums">
              {current.status.latest_import_id === null
                ? "None recorded"
                : `#${current.status.latest_import_id}`}
            </dd>
          </div>
          {current.status.failure_code && (
            <div>
              <dt>Import issue</dt>
              <dd>{newsReason(current.status.failure_code)}</dd>
            </div>
          )}
          <div>
            <dt>Checked</dt>
            <dd className="tabular-nums">
              {new Date(current.assessment.checked_at).toLocaleString()}
            </dd>
          </div>
        </dl>
      )}
      {compact && (
        <p>
          <a href="#calendar">View calendar checks</a>
        </p>
      )}
    </section>
  );
}
