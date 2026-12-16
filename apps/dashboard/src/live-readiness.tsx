import { useEffect, useId, useState } from "react";
import { getJSON } from "./api";
import { parseLiveReadiness, type LiveReadiness } from "./live-readiness-api";

export function LiveReadinessPanel({
  refreshToken = 0,
}: {
  refreshToken?: number;
}) {
  const id = useId();
  const [data, setData] = useState<LiveReadiness | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    setData(null);
    setFailed(false);
    getJSON("/api/research/live-readiness", controller.signal)
      .then(parseLiveReadiness)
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
  const stop =
    data?.emergency_stop_engaged === true
      ? "Engaged"
      : data?.emergency_stop_engaged === false
        ? "Not engaged"
        : "Unknown";
  return (
    <section className="collection" aria-labelledby={id}>
      <div className="section-heading">
        <h2 id={id}>Live-readiness assessment</h2>
        <span>PHASE 11</span>
      </div>
      <p role="status">
        {failed
          ? "Live-readiness report unavailable. Live trading remains locked."
          : !data
            ? "Loading live-readiness…"
            : "Live trading is locked. This report is not authorization to enable it."}
      </p>
      {data && (
        <>
          <dl className="configuration">
            <div>
              <dt>Status</dt>
              <dd>{data.status.replaceAll("_", " ")}</dd>
            </div>
            <div>
              <dt>Command channel</dt>
              <dd>Not armed</dd>
            </div>
            <div>
              <dt>Emergency stop</dt>
              <dd>{stop}</dd>
            </div>
            <div>
              <dt>Empirical acceptance</dt>
              <dd>
                {data.empirical.status === "READY_FOR_HUMAN_REVIEW"
                  ? "Markers present — still blocked pending review"
                  : `Blocked — ${data.empirical.missing.length} licensed items missing`}
              </dd>
            </div>
            <div>
              <dt>November 15–20 ticks</dt>
              <dd>
                {data.holdout?.completeness === "OPERATOR_SKIPPED"
                  ? "Skipped — not an accepted holdout"
                  : (data.holdout?.completeness ?? "Unavailable")}
              </dd>
            </div>
            <div>
              <dt>Broker observation</dt>
              <dd>
                {data.producers.broker.status === "CURRENT"
                  ? "Fresh observation — not a live feed"
                  : "Stale or unavailable"}
              </dd>
            </div>
            <div>
              <dt>Calendar observation</dt>
              <dd>
                {data.producers.calendar.status === "CURRENT"
                  ? "Fresh snapshot — not a live feed"
                  : "Stale or unavailable"}
              </dd>
            </div>
            <div>
              <dt>OpenBB</dt>
              <dd>
                {data.external_stack.libraries.openbb.status ===
                "LIBRARY_PRESENT"
                  ? "Library present — research only"
                  : "Not installed — research only"}
              </dd>
            </div>
            <div>
              <dt>GS Quant</dt>
              <dd>
                {data.external_stack.libraries.gs_quant.status ===
                "LIBRARY_PRESENT"
                  ? "Library present — research only"
                  : "Not installed — research only"}
              </dd>
            </div>
            <div>
              <dt>Agent skills</dt>
              <dd>
                {data.external_stack.libraries.agent_skills.status ===
                "SKILLS_PRESENT"
                  ? "Local skills present — cannot dispatch"
                  : "Skills missing — cannot dispatch"}
              </dd>
            </div>
            <div>
              <dt>Alpaca paper</dt>
              <dd>
                {data.external_stack.libraries.alpaca.status ===
                "PAPER_ACCOUNT_OBSERVED"
                  ? "Paper observed — orders refused"
                  : data.external_stack.libraries.alpaca.status ===
                      "LIVE_REFUSED"
                    ? "Live refused"
                    : "Paper unwired or keys missing — orders refused"}
              </dd>
            </div>
            <div>
              <dt>Socratic grill</dt>
              <dd>
                {data.socratic_gate.latest?.status === "PASSED"
                  ? "Passed — still cannot dispatch"
                  : "Incomplete — still cannot dispatch"}
              </dd>
            </div>
            <div>
              <dt>Latest intent</dt>
              <dd>
                {data.intent_ledger.latest
                  ? `${data.intent_ledger.latest.state.replaceAll("_", " ")} — not a broker order`
                  : "None recorded — not a broker order"}
              </dd>
            </div>
            <div>
              <dt>Outstanding defects</dt>
              <dd>{data.outstanding_defects.length}</dd>
            </div>
          </dl>
          <p>{data.note}</p>
        </>
      )}
    </section>
  );
}
