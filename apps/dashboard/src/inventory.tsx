import { useEffect, useId, useState } from "react";
import { getJSON } from "./api";
import { parseInventory, type InventoryStatus } from "./inventory-api";
import {
  parseBaseline,
  baselineMessage,
  type BaselineStatus,
} from "./baseline-api";
export function InventoryPanel() {
  const id = useId();
  const [data, setData] = useState<InventoryStatus | null>(null);
  const [baseline, setBaseline] = useState<BaselineStatus | null>(null);
  const [tick, setTick] = useState(Date.now());
  useEffect(() => {
    const controller = new AbortController();
    let active = false;
    const read = async () => {
      if (document.hidden || active) return;
      active = true;
      try {
        const [inventoryResult, baselineResult] = await Promise.allSettled([
          getJSON("/api/bridge/inventory", controller.signal).then(
            parseInventory,
          ),
          getJSON("/api/bridge/baseline", controller.signal).then(
            parseBaseline,
          ),
        ]);
        if (!controller.signal.aborted) {
          setData(
            inventoryResult.status === "fulfilled"
              ? inventoryResult.value
              : null,
          );
          setBaseline(
            baselineResult.status === "fulfilled" ? baselineResult.value : null,
          );
          setTick(Date.now());
        }
      } catch {
        if (!controller.signal.aborted) {
          setData(null);
          setBaseline(null);
        }
      } finally {
        active = false;
      }
    };
    void read();
    const timer = window.setInterval(() => {
      void read();
    }, 5000);
    const clock = window.setInterval(() => setTick(Date.now()), 1000);
    const visible = () => {
      setTick(Date.now());
      void read();
    };
    document.addEventListener("visibilitychange", visible);
    return () => {
      controller.abort();
      window.clearInterval(timer);
      window.clearInterval(clock);
      document.removeEventListener("visibilitychange", visible);
    };
  }, []);
  const received = data?.received_at ? Date.parse(data.received_at) : null;
  const current =
    data?.state === "EVIDENCE_AVAILABLE" &&
    received !== null &&
    received <= tick &&
    tick - received <= 45000
      ? data
      : null;
  const counts = [
    ["Pending orders", current?.active_order_count],
    ["Historical orders", current?.history_order_count],
    ["Deals", current?.deal_count],
    ["Observed positions", current?.position_count],
    [
      "Order references outside this evidence",
      current?.unmatched_order_references,
    ],
  ];
  return (
    <section className="collection" aria-labelledby={id}>
      <div className="section-heading">
        <h2 id={id}>Reconciliation evidence</h2>
        <span>UNVERIFIED</span>
      </div>
      <p role="status">
        {current
          ? "Broker evidence received for review"
          : "Current order and deal evidence unavailable"}
      </p>
      {current && (
        <p>
          History window: {new Date(current.window_start!).toLocaleString()} —{" "}
          {new Date(current.window_end!).toLocaleString()}. Updated{" "}
          {new Date(current.received_at!).toLocaleTimeString()}.
        </p>
      )}
      <h3>Observed starting baseline</h3>
      <p role="status">
        {baseline
          ? baselineMessage(baseline, tick)
          : "Baseline status unavailable"}
      </p>
      {baseline?.baseline_at && (
        <p>
          Historical starting balance: {baseline.starting_balance}{" "}
          {baseline.currency} · Recorded{" "}
          {new Date(baseline.baseline_at).toLocaleString()}. This is a stored
          reference, not a current balance.
        </p>
      )}
      {baseline?.coverage &&
        baseline.valid_until &&
        tick >= Date.parse(baseline.checked_at) &&
        tick <= Date.parse(baseline.valid_until) && (
          <p>
            History coverage:{" "}
            {new Date(baseline.coverage.from).toLocaleString()} —{" "}
            {new Date(baseline.coverage.through).toLocaleString()}.{" "}
            {baseline.coverage.archived_windows} saved windows checked
            {baseline.coverage.state === "CONTIGUOUS_ARCHIVE"
              ? "; overlapping evidence extends beyond the latest 24-hour download"
              : " against the current download"}
            . Coverage is not trading approval.
          </p>
        )}
      {baseline?.cashflow &&
        baseline.valid_until &&
        tick >= Date.parse(baseline.checked_at) &&
        tick <= Date.parse(baseline.valid_until) && (
          <>
            <h3>Supported cashflow comparison</h3>
            <p>
              Amounts in {baseline.currency}. This is an observed evidence
              check, not full reconciliation or trading approval.
            </p>
            <dl className="configuration">
              {[
                ["Trading profit", baseline.cashflow.trade_profit],
                ["Balance operations", baseline.cashflow.balance_operations],
                ["Commission", baseline.cashflow.commission],
                ["Swap", baseline.cashflow.swap],
                ["Fees", baseline.cashflow.fees],
                ["Expected balance", baseline.cashflow.expected_balance],
                ["Observed balance", baseline.cashflow.observed_balance],
                ["Difference", baseline.cashflow.difference],
              ].map(([label, value]) => (
                <div key={label}>
                  <dt>{label}</dt>
                  <dd>{value}</dd>
                </div>
              ))}
            </dl>
          </>
        )}
      <dl className="configuration">
        {counts.map(([label, count]) => (
          <div key={String(label)}>
            <dt>{label}</dt>
            <dd>{count ?? "Unavailable"}</dd>
          </div>
        ))}
      </dl>
      <p>
        A bounded history window cannot prove an opening balance, older position
        history or unknown submission outcomes. Unmatched references can belong
        to orders outside the window. No trading approval is issued.
      </p>
    </section>
  );
}
