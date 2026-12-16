import { useEffect, useId, useState } from "react";
import { getJSON } from "./api";
import { parseVendorImports, type VendorImports } from "./vendor-imports-api";

export function VendorImportsPanel({
  refreshToken = 0,
}: {
  refreshToken?: number;
}) {
  const id = useId();
  const [data, setData] = useState<VendorImports | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    setData(null);
    setFailed(false);
    getJSON("/api/research/vendor-imports", controller.signal)
      .then(parseVendorImports)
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
        <h2 id={id}>Vendor holdout imports</h2>
        <span>NOT ACCEPTED</span>
      </div>
      <p role="status">
        {failed
          ? "Vendor-import inspection unavailable. P&L was not loaded."
          : !data
            ? "Inspecting stored vendor holdout-import files…"
            : "Narrative P&L and trade lists are not shown. Fills remain unverified."}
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
                {file.status.replaceAll("_", " ")} · {file.evidence_count}{" "}
                evidence attachments · fills unverified
              </dd>
            </div>
          ))}
          <div>
            <dt>P&L</dt>
            <dd>Not returned</dd>
          </div>
        </dl>
      )}
    </section>
  );
}
