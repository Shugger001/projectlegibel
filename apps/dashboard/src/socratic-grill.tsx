import { useEffect, useId, useState, type FormEvent } from "react";
import { getJSON, postJSON } from "./api";
import {
  parseSocraticQuestions,
  parseSocraticReview,
  type SocraticQuestions,
  type SocraticReview,
} from "./socratic-api";

const CALENDAR = ["missing", "stale", "current"] as const;
const MODES = [
  "live locked",
  "not armed",
  "none",
  "locked",
  "not authorized",
  "no broker orders",
] as const;

function commandId(): string {
  return crypto.randomUUID();
}

export function SocraticGrill({
  refreshToken = 0,
  onRecorded,
}: {
  refreshToken?: number;
  onRecorded?: () => void;
}) {
  const id = useId();
  const [questions, setQuestions] = useState<SocraticQuestions | null>(null);
  const [failed, setFailed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [review, setReview] = useState<SocraticReview | null>(null);
  const [reviewError, setReviewError] = useState(false);
  const [recordId, setRecordId] = useState(commandId);
  const [answers, setAnswers] = useState<Record<string, string>>({
    thesis: "",
    invalidation: "",
    max_loss: "",
    calendar: "",
    mode: "live locked",
  });

  useEffect(() => {
    const controller = new AbortController();
    setQuestions(null);
    setFailed(false);
    getJSON("/api/research/socratic-gate/questions", controller.signal)
      .then(parseSocraticQuestions)
      .then((data) => {
        if (!controller.signal.aborted) {
          setQuestions(data);
          setFailed(false);
        }
      })
      .catch(() => {
        if (!controller.signal.aborted) {
          setQuestions(null);
          setFailed(true);
        }
      });
    return () => controller.abort();
  }, [refreshToken]);

  function update(key: string, value: string) {
    setAnswers((current) => ({ ...current, [key]: value }));
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!questions || busy) return;
    setBusy(true);
    setReviewError(false);
    const controller = new AbortController();
    try {
      const recorded = parseSocraticReview(
        await postJSON(
          "/api/research/socratic-gate/reviews",
          { command_id: recordId, answers },
          controller.signal,
        ),
      );
      setReview(recorded);
      setRecordId(commandId());
      onRecorded?.();
    } catch {
      setReview(null);
      setReviewError(true);
    } finally {
      setBusy(false);
    }
  }

  const field = (key: string) =>
    questions?.questions.find((item) => item.id === key);

  return (
    <section className="collection" aria-labelledby={id}>
      <div className="section-heading">
        <h2 id={id}>Socratic research grill</h2>
        <span>RESEARCH ONLY</span>
      </div>
      <p className="section-detail">
        Recording answers does not place an order, arm demo dispatch, or unlock
        live trading. Unlock or send modes are not offered.
      </p>
      {failed && (
        <p role="alert">Socratic questions unavailable. The grill is closed.</p>
      )}
      {!failed && !questions && (
        <p role="status">Loading socratic questions…</p>
      )}
      {questions && (
        <form
          className="socratic-grill"
          onSubmit={(event) => void submit(event)}
        >
          <p>
            Research record {recordId}. This identifier is not a broker order.
          </p>
          <label>
            {field("thesis")?.prompt ?? "Thesis"}
            <textarea
              required
              minLength={8}
              name="thesis"
              value={answers.thesis}
              onChange={(event) => update("thesis", event.target.value)}
            />
          </label>
          <label>
            {field("invalidation")?.prompt ?? "Invalidation"}
            <textarea
              required
              minLength={8}
              name="invalidation"
              value={answers.invalidation}
              onChange={(event) => update("invalidation", event.target.value)}
            />
          </label>
          <label>
            {field("max_loss")?.prompt ?? "Intended loss"}
            <textarea
              required
              minLength={8}
              name="max_loss"
              value={answers.max_loss}
              onChange={(event) => update("max_loss", event.target.value)}
            />
          </label>
          <label>
            {field("calendar")?.prompt ?? "Calendar"}
            <select
              required
              name="calendar"
              value={answers.calendar}
              onChange={(event) => update("calendar", event.target.value)}
            >
              <option value="" disabled>
                Classify calendar evidence
              </option>
              {CALENDAR.map((item) => (
                <option key={item} value={item}>
                  {item}
                </option>
              ))}
            </select>
          </label>
          <label>
            {field("mode")?.prompt ?? "Runtime"}
            <select
              required
              name="mode"
              value={answers.mode}
              onChange={(event) => update("mode", event.target.value)}
            >
              {MODES.map((item) => (
                <option key={item} value={item}>
                  {item}
                </option>
              ))}
            </select>
          </label>
          <button type="submit" disabled={busy}>
            {busy ? "Recording…" : "Record research answers"}
          </button>
        </form>
      )}
      {reviewError && (
        <p role="alert">The grill could not be recorded. No order was sent.</p>
      )}
      {review && (
        <p role="status">
          {review.status === "PASSED"
            ? "Grill passed — still cannot dispatch."
            : `Grill failed (${review.reason_codes.join(", ") || "unspecified"}). Still cannot dispatch.`}
        </p>
      )}
    </section>
  );
}
