import { useEffect, useId, useState } from "react";
import { getJSON } from "./api";
import { parseZipIntakes, type ZipIntakes } from "./zip-intakes-api";

export function ZipIntakesPanel({
  refreshToken = 0,
}: {
  refreshToken?: number;
}) {
  const id = useId();
  const [data, setData] = useState<ZipIntakes | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    setData(null);
    setFailed(false);
    getJSON("/api/research/zip-intakes", controller.signal)
      .then(parseZipIntakes)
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
        <h2 id={id}>ZIP intake sidecars</h2>
        <span>RIGHTS NOT RECORDED</span>
      </div>
      <p role="status">
        {failed
          ? "ZIP-intake inspection unavailable. Archives were not restaged."
          : !data
            ? "Inspecting stored ZIP intake sidecars…"
            : "Rights stay unrecorded. Archives are not restaged."}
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
              <dt>{file.archive}</dt>
              <dd>
                {file.rows.toLocaleString()} rows ·{" "}
                {file.rights_attestation.replaceAll("_", " ")} ·{" "}
                {file.availability_basis.replaceAll("_", " ")}
              </dd>
            </div>
          ))}
        </dl>
      )}
    </section>
  );
}
