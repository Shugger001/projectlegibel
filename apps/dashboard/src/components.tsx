import { useEffect, useRef, useState } from "react";
import {
  display,
  getJSON,
  parsePage,
  type Health,
  type RecordPage,
} from "./api";
import { collections } from "./catalog";

export function Connections({ health }: { health: Health | null }) {
  const rows = [
    ["Backend", health ? "Responding" : "Unverified", "Local API"],
    ["Database", health?.database ?? "Unverified", "PostgreSQL"],
    ["Windows bridge", "See bridge status below", "Read-only telemetry"],
    ["Economic calendar", health?.calendar ?? "Unverified", "News coverage"],
  ];
  return (
    <section aria-labelledby="connection-title">
      <div className="section-heading">
        <h2 id="connection-title">Connection health</h2>
        <span>OBSERVED STATUS</span>
      </div>
      <div className="connections">
        {rows.map(([label, status, detail]) => (
          <article key={label}>
            <p className="connection-label">{label}</p>
            <strong
              className={
                status === "connected" || status === "Responding" ? "ok" : ""
              }
            >
              {status}
            </strong>
            <p>{detail}</p>
          </article>
        ))}
      </div>
    </section>
  );
}
export function Collection({
  name,
  initial,
}: {
  name: string;
  initial: RecordPage;
}) {
  const spec = collections[name];
  const [page, setPage] = useState(initial);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const controller = useRef<AbortController | null>(null);
  useEffect(() => () => controller.current?.abort(), []);
  async function more() {
    if (page.next_before === null || loading) return;
    setLoading(true);
    setError("");
    controller.current = new AbortController();
    try {
      const next = parsePage(
        await getJSON(
          `/api/records/${name}?limit=20&before=${page.next_before}`,
          controller.current.signal,
        ),
      );
      setPage((old) => ({
        ...next,
        records: [...old.records, ...next.records],
      }));
    } catch {
      if (!controller.current.signal.aborted)
        setError("Older records could not be loaded. Try again.");
    } finally {
      setLoading(false);
    }
  }
  return (
    <section className="collection" aria-labelledby={`title-${name}`}>
      <div className="section-heading">
        <h2 id={`title-${name}`}>{spec.title}</h2>
        <span>
          {page.total} STORED {page.total === 1 ? "RECORD" : "RECORDS"}
        </span>
      </div>
      <p className="section-detail">{spec.detail}</p>
      {page.records.length === 0 ? (
        <div className="empty-state">
          <span className="empty-mark" aria-hidden="true">
            —
          </span>
          <div>
            <h3>{spec.empty}</h3>
            <p>
              Records appear after their source has been connected or imported.
            </p>
            <a href="#health">
              Review system health <span aria-hidden="true">↗</span>
            </a>
          </div>
        </div>
      ) : (
        <div
          className="table-scroll"
          role="region"
          aria-label={`${spec.title} records`}
          tabIndex={0}
        >
          <table>
            <caption className="sr-only">
              {spec.title}. Dates are shown in your browser time zone. Most
              recently stored records first.
            </caption>
            <thead>
              <tr>
                {spec.columns.map(([field, label]) => (
                  <th key={field} scope="col">
                    {label}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {page.records.map((row) => (
                <tr key={String(row.id)}>
                  {spec.columns.map(([field]) => (
                    <td key={field}>{display(row[field], field)}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {name === "datasets" && page.records.length > 0 && (
        <DatasetInspector ids={page.records.map((row) => Number(row.id))} />
      )}
      {page.next_before !== null && (
        <div className="pagination">
          <span>
            Showing {page.records.length} of {page.total} recorded entries
          </span>
          <button onClick={() => void more()} disabled={loading}>
            {loading ? "Loading…" : "Load older records"}
          </button>
        </div>
      )}
      {error && (
        <p role="alert" className="inline-error">
          {error}
        </p>
      )}
    </section>
  );
}

export function UnavailableMetrics({ labels }: { labels: string[] }) {
  return (
    <div className="metrics">
      {labels.map((label) => (
        <article key={label}>
          <p>{label}</p>
          <strong>Unavailable</strong>
          <span>No verified current observation</span>
        </article>
      ))}
    </div>
  );
}

export function Configuration({ values }: { values: Record<string, string> }) {
  return (
    <section className="collection">
      <div className="section-heading">
        <h2>Current configuration</h2>
        <span>READ-ONLY</span>
      </div>
      <p className="section-detail">
        These settings describe the current application. They do not establish
        that risk or news enforcement is implemented.
      </p>
      <dl className="configuration">
        {Object.entries(values).map(([key, value]) => (
          <div key={key}>
            <dt>{key.replaceAll("_", " ")}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

type Diagnostics = {
  dataset_id: number;
  artifacts_intact: boolean;
  artifact_sha256: string;
  manifest_sha256: string;
  report: {
    status: string;
    error_count: number;
    validator_version: string;
    live_eligible: false;
    issues_truncated: boolean;
    issues: { code: string; row: number | null; explanation: string }[];
  };
};
function DatasetInspector({ ids }: { ids: number[] }) {
  const [selected, setSelected] = useState(ids[0]);
  const [result, setResult] = useState<Diagnostics | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const controller = useRef<AbortController | null>(null);
  useEffect(() => () => controller.current?.abort(), []);
  async function inspect() {
    controller.current?.abort();
    controller.current = new AbortController();
    setLoading(true);
    setResult(null);
    setError("");
    try {
      const data = (await getJSON(
        `/api/market-data/datasets/${selected}/report`,
        controller.current.signal,
      )) as Diagnostics;
      if (
        data.dataset_id !== selected ||
        typeof data.artifacts_intact !== "boolean" ||
        !data.report ||
        data.report.live_eligible !== false ||
        !Array.isArray(data.report.issues)
      )
        throw Error("Invalid report");
      setResult(data);
    } catch {
      if (!controller.current.signal.aborted)
        setError("Validation report unavailable. Refresh and try again.");
    } finally {
      setLoading(false);
    }
  }
  return (
    <div className="dataset-inspector">
      <div className="inspector-controls">
        <label>
          Dataset report{" "}
          <select
            value={selected}
            disabled={loading}
            onChange={(event) => {
              setSelected(Number(event.target.value));
              setResult(null);
              setError("");
            }}
          >
            {ids.map((id) => (
              <option key={id} value={id}>
                Dataset {id}
              </option>
            ))}
          </select>
        </label>
        <button disabled={loading} onClick={() => void inspect()}>
          {loading ? "Reading…" : "Inspect validation"}
        </button>
      </div>
      {error && (
        <p role="alert" className="inline-error">
          {error}
        </p>
      )}
      {result && (
        <section
          aria-label={`Validation for dataset ${result.dataset_id}`}
          className="validation-report"
        >
          <h3>
            Dataset {result.dataset_id} · {result.report.status}
          </h3>
          <p className="artifact-hash">
            Source SHA-256: {result.artifact_sha256}
          </p>
          <p className="artifact-hash">
            Manifest SHA-256: {result.manifest_sha256}
          </p>
          <p>
            Validator {result.report.validator_version} ·{" "}
            {result.report.error_count} errors · Source artifacts{" "}
            {result.artifacts_intact ? "intact" : "unavailable or corrupted"}
          </p>
          <p>Historical research only. Live eligibility remains disabled.</p>
          {result.report.issues.length > 0 ? (
            <ul>
              {result.report.issues.map((issue, index) => (
                <li key={index}>
                  <strong>{issue.code}</strong>
                  {issue.row !== null ? ` · CSV row ${issue.row}` : ""} —{" "}
                  {issue.explanation}
                </li>
              ))}
            </ul>
          ) : (
            <p>No structural validation errors recorded.</p>
          )}
          {result.report.issues_truncated && (
            <p>
              Only the first 100 issues are shown. The error count includes all
              detected issues.
            </p>
          )}
        </section>
      )}
    </div>
  );
}

export function RiskSafetyStatus() {
  const [status, setStatus] = useState<{
    emergency_stop_engaged: boolean;
    generation: number;
    reason: string;
    updated_at: string;
  } | null>(null);
  const [error, setError] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    void getJSON("/api/risk/status", controller.signal)
      .then((value) => {
        const data = value as Record<string, unknown>;
        if (
          !data ||
          typeof data.emergency_stop_engaged !== "boolean" ||
          typeof data.generation !== "number" ||
          typeof data.reason !== "string" ||
          typeof data.updated_at !== "string" ||
          data.execution_eligible !== false
        )
          throw Error("Invalid safety status");
        setStatus(
          data as {
            emergency_stop_engaged: boolean;
            generation: number;
            reason: string;
            updated_at: string;
          },
        );
      })
      .catch(() => {
        if (!controller.signal.aborted) setError(true);
      });
    return () => controller.abort();
  }, []);
  return (
    <section className="notice" aria-label="Emergency stop status">
      <strong>
        {error
          ? "Safety state unavailable — entries blocked"
          : status
            ? `Emergency stop ${status.emergency_stop_engaged ? "engaged" : "disengaged"}`
            : "Checking durable safety state…"}
      </strong>
      {status && (
        <p>
          Generation {status.generation} · {status.reason.replaceAll("_", " ")}{" "}
          · Last changed {new Date(status.updated_at).toLocaleString()}
        </p>
      )}
      <p>
        Stop new-entry approvals with the audited local command below. Existing
        positions are not closed. Resuming requires verified recovery and is
        unavailable in this phase.
      </p>
      <code className="stop-command">
        .venv/bin/python scripts/risk_control.py engage --reason "Operator
        emergency stop"
      </code>
    </section>
  );
}
