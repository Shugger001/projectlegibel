import { useEffect, useState } from "react";
import { getJSON, parsePage } from "./api";

export function SavedBacktestPicker({
  selected,
  onSelect,
}: {
  selected: string;
  onSelect: (id: string) => void;
}) {
  const [runs, setRuns] = useState<number[]>([]);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    getJSON("/api/records/backtests?limit=20", controller.signal)
      .then(parsePage)
      .then((page) => {
        if (!controller.signal.aborted) {
          setRuns(
            page.records.flatMap(({ id }) =>
              typeof id === "number" && Number.isSafeInteger(id) && id > 0
                ? [id]
                : [],
            ),
          );
        }
      })
      .catch(() => {
        if (!controller.signal.aborted) setFailed(true);
      });
    return () => controller.abort();
  }, []);

  return (
    <select
      aria-label="Backtest run"
      value={selected}
      onChange={(event) => onSelect(event.target.value)}
    >
      <option value="">EURUSD · Nov 2–5 · not accepted</option>
      <option value="week-two">EURUSD · Nov 10–12 · not accepted</option>
      {runs.map((id) => (
        <option key={id} value={id}>
          Saved run #{id}
        </option>
      ))}
      {failed && <option disabled>Saved runs unavailable</option>}
    </select>
  );
}

export function SavedBacktest({ id }: { id: string }) {
  const [report, setReport] = useState<{
    status: string;
    sha256: string;
    body: string;
  }>();
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    getJSON(`/api/research/backtests/${id}/report`, controller.signal)
      .then((value) => {
        const response = value as {
          run_id?: unknown;
          execution_eligible?: unknown;
          report?: {
            status?: unknown;
            artifact_sha256?: unknown;
            execution_eligible?: unknown;
          };
        } | null;
        const payload = response?.report;
        if (
          response?.run_id !== Number(id) ||
          response.execution_eligible !== false ||
          payload?.execution_eligible !== false ||
          typeof payload.status !== "string" ||
          typeof payload.artifact_sha256 !== "string"
        )
          throw new Error("Invalid research report");
        if (!controller.signal.aborted) {
          setReport({
            status: payload.status,
            sha256: payload.artifact_sha256,
            body: JSON.stringify(payload, null, 2),
          });
        }
      })
      .catch(() => {
        if (!controller.signal.aborted) setFailed(true);
      });
    return () => controller.abort();
  }, [id]);

  if (failed) return <p role="alert">Saved run #{id} could not be loaded.</p>;
  if (!report) return <p role="status">Loading saved run #{id}…</p>;
  return (
    <div className="saved-backtest-report">
      <p>
        <strong>Saved run #{id}</strong> · {report.status}
      </p>
      <p className="artifact-hash">SHA-256 {report.sha256}</p>
      <details>
        <summary>View report and assumptions</summary>
        <pre tabIndex={0}>{report.body}</pre>
      </details>
    </div>
  );
}
