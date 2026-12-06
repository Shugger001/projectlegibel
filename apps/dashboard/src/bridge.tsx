import { useEffect, useId, useState } from "react";
import { getJSON } from "./api";
import { historicalBidMoves } from "./market-preview";
import {
  currentBridgeState,
  parseBridgeStatus,
  type BridgeStatus,
} from "./bridge-api";
const copy: Record<string, string> = {
  NOT_CONNECTED: "Awaiting the Windows sender",
  DISCONNECTED: "Windows bridge disconnected",
  UNAVAILABLE: "Broker observation unavailable",
  STALE_BROKER_QUOTES: "Bridge reachable · broker quotes stale",
  FRESH_OBSERVATION: "Fresh demo observation received",
};
export function BridgeStatusPanel({ compact = false }: { compact?: boolean }) {
  const id = useId();
  const [data, setData] = useState<BridgeStatus | null>(null);
  const [failed, setFailed] = useState(false);
  const [tick, setTick] = useState(Date.now());
  useEffect(() => {
    const controller = new AbortController();
    let active = false;
    const update = async () => {
      if (active || document.hidden) return;
      active = true;
      try {
        const result = parseBridgeStatus(
          await getJSON("/api/bridge/status", controller.signal),
        );
        if (!controller.signal.aborted) {
          setData(result);
          setFailed(false);
        }
      } catch {
        if (!controller.signal.aborted) {
          setData(null);
          setFailed(true);
        }
      } finally {
        active = false;
      }
    };
    void update();
    const timer = window.setInterval(() => {
      void update();
    }, 1000);
    const clock = window.setInterval(() => setTick(Date.now()), 100);
    const visible = () => {
      setTick(Date.now());
      void update();
    };
    document.addEventListener("visibilitychange", visible);
    return () => {
      controller.abort();
      window.clearInterval(timer);
      window.clearInterval(clock);
      document.removeEventListener("visibilitychange", visible);
    };
  }, []);
  const state = data ? currentBridgeState(data, tick) : null;
  const live = state === "FRESH_OBSERVATION" ? data?.data : null;
  const account = live?.account;
  const observed = data?.captured_at
    ? new Date(data.captured_at).toLocaleString()
    : null;
  const metrics = [
    ["Account balance", account?.balance],
    ["Account equity", account?.equity],
    ["Free margin", account?.free_margin],
    ["Open positions", live ? String(live.positions.length) : undefined],
  ];
  if (compact) {
    const availableSymbols =
      live?.quotes.map((quote) => quote.symbol) ?? data?.symbols;
    const symbols = availableSymbols?.length
      ? availableSymbols
      : Object.keys(historicalBidMoves);
    return (
      <section className="market-strip" aria-label="Demo market quotes">
        {symbols.map((symbol) => {
          const quote = live?.quotes.find((item) => item.symbol === symbol);
          const moves =
            historicalBidMoves[symbol.toUpperCase().replace(/M$/, "")];
          const floor = moves ? Math.min(...moves) : 0;
          const range = moves ? Math.max(...moves) - floor : 0;
          return (
            <a key={symbol} href="#market" className="market-card">
              <span className="market-mark" aria-hidden="true">
                {symbol.slice(0, 1)}
              </span>
              <div>
                <strong>{symbol}</strong>
                <span>{quote ? `Bid ${quote.bid}` : "Quote unavailable"}</span>
              </div>
              {moves && (
                <span
                  className="market-trend"
                  title="Historical bid movement · October 2026"
                  aria-label="Historical bid movement from October 2026"
                >
                  <span
                    className="market-spark"
                    aria-hidden="true"
                    style={{
                      clipPath: `polygon(0% 100%, ${moves
                        .map(
                          (value, index) =>
                            `${(index * 100) / (moves.length - 1)}% ${90 - ((value - floor) * 80) / (range || 1)}%`,
                        )
                        .join(", ")}, 100% 100%)`,
                    }}
                  />
                  <span>Oct 2026</span>
                </span>
              )}
            </a>
          );
        })}
        <a href="#market" className="market-card">
          <span className="market-mark" aria-hidden="true">
            ◇
          </span>
          <div>
            <strong>Demo equity</strong>
            <span>
              {account
                ? `${account.equity} ${account.currency}`
                : "Unavailable"}
            </span>
          </div>
        </a>
        <a href="#health" className="market-card">
          <span className="market-mark" aria-hidden="true">
            ↗
          </span>
          <div>
            <strong>Broker feed</strong>
            <span>{live ? "Fresh observation" : "Awaiting fresh quotes"}</span>
          </div>
        </a>
      </section>
    );
  }
  return (
    <section className="collection bridge-panel" aria-labelledby={id}>
      <div className="section-heading">
        <h2 id={id}>Windows demo account</h2>
        <span>READ ONLY · DEMO</span>
      </div>
      <p role="status">
        {failed
          ? "Bridge status cannot be checked"
          : state
            ? copy[state]
            : "Checking bridge status…"}
      </p>
      <p className="bridge-timestamp">
        {data?.received_at
          ? `Last authenticated update: ${new Date(data.received_at).toLocaleString()}`
          : "No authenticated update received."}
        {observed && ` · Broker observation: ${observed}`}
      </p>
      <div className="metrics bridge-metrics">
        {metrics.map(([label, value]) => (
          <article key={label}>
            <p>{label}</p>
            <strong>{value ?? "Unavailable"}</strong>
            <span>
              {value === undefined
                ? "No verified current observation"
                : label === "Open positions"
                  ? "Observed positions · unreconciled"
                  : account?.currency}
            </span>
          </article>
        ))}
      </div>
      <h3>Broker quotes</h3>
      {live ? (
        <div
          className="table-scroll"
          tabIndex={0}
          role="region"
          aria-label="Current demo broker quotes"
        >
          <table>
            <caption className="sr-only">
              Verified quotes; prices expire two seconds after the oldest source
              observation
            </caption>
            <thead>
              <tr>
                {["Symbol", "Bid", "Ask", "Spread (price)", "Quote time"].map(
                  (label) => (
                    <th key={label} scope="col">
                      {label}
                    </th>
                  ),
                )}
              </tr>
            </thead>
            <tbody>
              {live.quotes.map((q) => (
                <tr key={q.symbol}>
                  <th scope="row">{q.symbol}</th>
                  <td>{q.bid}</td>
                  <td>{q.ask}</td>
                  <td>{q.spread}</td>
                  <td>
                    <time dateTime={q.observed_at}>
                      {new Date(q.observed_at).toLocaleTimeString()}
                    </time>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <p>Quotes unavailable. Stale prices are hidden.</p>
      )}
      <h3>Open positions</h3>
      {!live ? (
        <p>Position data unavailable.</p>
      ) : live.positions.length === 0 ? (
        <p>
          No open positions in this fresh observation. Order and deal
          reconciliation remains unverified.
        </p>
      ) : (
        <div
          className="table-scroll"
          tabIndex={0}
          role="region"
          aria-label="Observed demo positions"
        >
          <table>
            <caption className="sr-only">
              Current observed positions, not reconciliation proof
            </caption>
            <thead>
              <tr>
                {[
                  "Ticket",
                  "Symbol",
                  "Side",
                  "Volume",
                  "Entry",
                  "Current",
                  "Stop loss",
                  "Take profit",
                  "Floating P&L",
                  "Opened",
                ].map((label) => (
                  <th key={label} scope="col">
                    {label}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {live.positions.map((p) => (
                <tr key={p.ticket}>
                  <th scope="row">{p.ticket}</th>
                  <td>{p.symbol}</td>
                  <td>{p.side}</td>
                  <td>{p.volume}</td>
                  <td>{p.entry_price}</td>
                  <td>{p.current_price}</td>
                  <td>{p.stop_loss}</td>
                  <td>{p.take_profit}</td>
                  <td>
                    {p.floating_profit} {account?.currency}
                  </td>
                  <td>
                    <time dateTime={p.opened_at}>
                      {new Date(p.opened_at).toLocaleString()}
                    </time>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <p>
        Trading locked. Observations do not authorize orders. Daily P&L,
        drawdown and risk utilization remain unavailable until independently
        verified.
      </p>
    </section>
  );
}
