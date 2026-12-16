import { useEffect, useId, useState } from "react";
import { getJSON } from "./api";
import { parseBrokerNotes, type BrokerNotes } from "./broker-notes-api";

export function BrokerNotesPanel({
  refreshToken = 0,
}: {
  refreshToken?: number;
}) {
  const id = useId();
  const [data, setData] = useState<BrokerNotes | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    setData(null);
    setFailed(false);
    getJSON("/api/research/broker-notes", controller.signal)
      .then(parseBrokerNotes)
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
        <h2 id={id}>Current screenshots and support notes</h2>
        <span>NOT HISTORICAL</span>
      </div>
      <p role="status">
        {failed
          ? "Broker-note inspection unavailable. Historical costs remain missing."
          : !data
            ? "Inspecting stored screenshots and support notes…"
            : "Displayed commission, swap and tick values are not copied as October history."}
      </p>
      {data && (
        <dl className="configuration">
          <div>
            <dt>Inspection</dt>
            <dd>{data.status.replaceAll("_", " ")}</dd>
          </div>
          <div>
            <dt>Notes</dt>
            <dd>{data.file_count}</dd>
          </div>
          {data.files.map((file) => (
            <div key={file.name}>
              <dt>{file.status.replaceAll("_", " ")}</dt>
              <dd>
                {file.image_count} images · account category unverified · specs
                unconfirmed
              </dd>
            </div>
          ))}
          <div>
            <dt>Historical applicability</dt>
            <dd>Unverified</dd>
          </div>
        </dl>
      )}
    </section>
  );
}
