import { useEffect, useId, useState } from "react";
import { getJSON } from "./api";
import {
  parseCommandChannel,
  type CommandChannel,
} from "./command-channel-api";

export function CommandChannelPanel({
  refreshToken = 0,
}: {
  refreshToken?: number;
}) {
  const id = useId();
  const [data, setData] = useState<CommandChannel | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    setData(null);
    setFailed(false);
    getJSON("/api/research/command-channel", controller.signal)
      .then(parseCommandChannel)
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
        <h2 id={id}>Demo command channel</h2>
        <span>NOT ARMED</span>
      </div>
      <p role="status">
        {failed
          ? "Command channel report unavailable. The channel remains unarmed."
          : !data
            ? "Loading command channel…"
            : "Authenticated envelopes are reviewed only. MetaTrader is not contacted."}
      </p>
      {data && (
        <dl className="configuration">
          <div>
            <dt>Channel</dt>
            <dd>Not armed</dd>
          </div>
          <div>
            <dt>Journal</dt>
            <dd>{data.journal.replaceAll("_", " ")}</dd>
          </div>
          <div>
            <dt>Seen envelopes</dt>
            <dd>{data.seen_commands}</dd>
          </div>
          <div>
            <dt>Broker contacted</dt>
            <dd>No</dd>
          </div>
          <div>
            <dt>Dispatch</dt>
            <dd>Not attempted</dd>
          </div>
        </dl>
      )}
    </section>
  );
}
