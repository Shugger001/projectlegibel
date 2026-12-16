import { useEffect, useId, useState } from "react";
import { getJSON } from "./api";
import { parseReplayScripts, type ReplayScripts } from "./replay-scripts-api";

export function ReplayScriptsPanel({
  refreshToken = 0,
}: {
  refreshToken?: number;
}) {
  const id = useId();
  const [data, setData] = useState<ReplayScripts | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    setData(null);
    setFailed(false);
    getJSON("/api/research/replay-scripts", controller.signal)
      .then(parseReplayScripts)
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
        <h2 id={id}>Holdout replay scripts</h2>
        <span>NOT RUN</span>
      </div>
      <p role="status">
        {failed
          ? "Replay-script inspection unavailable. The script was not executed."
          : !data
            ? "Inspecting stored holdout replay scripts…"
            : "These scripts are not executed here. Source text is not shown."}
      </p>
      {data && (
        <dl className="configuration">
          <div>
            <dt>Inspection</dt>
            <dd>{data.status.replaceAll("_", " ")}</dd>
          </div>
          <div>
            <dt>Files</dt>
            <dd>{data.file_count}</dd>
          </div>
          {data.files.map((file) => (
            <div key={file.name}>
              <dt>{file.name}</dt>
              <dd>
                {file.status.replaceAll("_", " ")} · {file.byte_count} bytes
              </dd>
            </div>
          ))}
        </dl>
      )}
    </section>
  );
}
