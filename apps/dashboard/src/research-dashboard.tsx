import { useEffect, useRef, useState, type MouseEvent } from "react";
import { SavedBacktest, SavedBacktestPicker } from "./saved-backtest";
import { novemberReplay, novemberWeekTwoReplay } from "./november-replay";

const usd = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "USD",
  maximumFractionDigits: 0,
});

function focusBacktest(event: MouseEvent<HTMLAnchorElement>) {
  event.preventDefault();
  document.getElementById("backtest-results")?.focus();
}

export function ResearchDashboard() {
  const [scenario, setScenario] = useState(1);
  const [savedRun, setSavedRun] = useState("");
  const chart = useRef<HTMLCanvasElement>(null);
  const weekTwo = savedRun === "week-two";
  const databaseRun = weekTwo ? "" : savedRun;
  const sessionDates = weekTwo ? "Nov 10–12, 2026" : "Nov 2–5, 2026";
  const scenarios = weekTwo ? novemberWeekTwoReplay : novemberReplay;
  const run = scenarios[scenario];

  useEffect(() => {
    const canvas = chart.current;
    const context = canvas?.getContext("2d");
    if (!canvas || !context) return;
    const draw = () => {
      const { width, height } = canvas.getBoundingClientRect();
      if (!width || !height) return;
      const scale = window.devicePixelRatio || 1;
      canvas.width = width * scale;
      canvas.height = height * scale;
      context.scale(scale, scale);
      const low = Math.min(...run.curve);
      const high = Math.max(...run.curve);
      const x = (index: number) => 4 + (index * (width - 8)) / run.trades;
      const y = (value: number) =>
        8 + ((high - value) * (height - 16)) / (high - low || 1);
      context.strokeStyle = "#253146";
      for (let line = 1; line < 5; line++) {
        context.beginPath();
        context.moveTo(0, (line * height) / 5);
        context.lineTo(width, (line * height) / 5);
        context.stroke();
      }
      context.strokeStyle = "#8c70ff";
      context.lineWidth = 2;
      context.beginPath();
      run.curve.forEach((value, index) => {
        if (index === 0) context.moveTo(x(index), y(value));
        else context.lineTo(x(index), y(value));
      });
      context.stroke();
    };
    const observer = new ResizeObserver(draw);
    observer.observe(canvas);
    draw();
    return () => observer.disconnect();
  }, [run, savedRun]);

  return (
    <div className="research-grid">
      <section className="collection research-card">
        <div className="section-heading">
          <h2>Strategy Research</h2>
          <a className="research-tab" href="#laboratory">
            Research →
          </a>
        </div>
        <a className="research-prompt" href="#laboratory">
          <span>Explore strategy replays, models, and validation evidence</span>
          <span className="research-arrow" aria-hidden="true">
            →
          </span>
        </a>
        <div className="research-links">
          <a href="#laboratory">Strategy laboratory</a>
          <a href="#market">Market monitor</a>
          <a href="#risk">Risk management</a>
        </div>
      </section>
      <section
        className="collection research-card"
        id="backtest-results"
        tabIndex={-1}
      >
        <div className="section-heading">
          <h2>Backtest Results</h2>
          <SavedBacktestPicker selected={savedRun} onSelect={setSavedRun} />
        </div>
        {databaseRun ? (
          <SavedBacktest key={databaseRun} id={databaseRun} />
        ) : (
          <>
            <div className="replay-options">
              {" "}
              <select
                aria-label="Adverse slippage per side"
                value={scenario}
                onChange={(event) => setScenario(Number(event.target.value))}
              >
                {scenarios.map(({ ticks }, index) => (
                  <option key={ticks} value={index}>
                    {ticks} {ticks === 1 ? "tick" : "ticks"}/side
                  </option>
                ))}
              </select>
            </div>
            <dl className="replay-metrics">
              <div>
                <dt>Net P&amp;L</dt>
                <dd className="replay-loss">{usd.format(Number(run.pnl))}</dd>
              </div>
              <div>
                <dt>Simulated trades</dt>
                <dd>{run.trades}</dd>
              </div>
              <div>
                <dt>Max drawdown</dt>
                <dd>{usd.format(Number(run.drawdown))}</dd>
              </div>
            </dl>
            <p className="replay-legend">
              <span /> Simulated P&amp;L
            </p>
            <canvas
              ref={chart}
              role="img"
              aria-label={`Cumulative simulated P&L through ${run.trades} closed trades, ending at ${usd.format(Number(run.pnl))}`}
            />
            <div className="chart-axis" aria-hidden="true">
              <span>0</span>
              {[1, 2, 3, 4].map((step) => (
                <span key={step}>{Math.round((run.trades * step) / 5)}</span>
              ))}
              <span>{run.trades} trades</span>
            </div>
            <p className="replay-caption">
              EURUSD M5 · {sessionDates} UTC · Conditional simulation
            </p>
          </>
        )}
      </section>
      <section className="collection research-card">
        <div className="section-heading">
          <h2>Research Activity</h2>
          <span className="workflow-state">
            {databaseRun ? `Run #${databaseRun}` : sessionDates}
          </span>
        </div>
        {databaseRun ? (
          <a
            href="#backtest-results"
            onClick={focusBacktest}
            className="dashboard-list-row"
          >
            <span aria-hidden="true">▥</span>
            <span>Saved backtest #{databaseRun}</span>
            <span>Report →</span>
          </a>
        ) : (
          [
            [
              "↗",
              "Market data",
              "Exness EURUSD bid/ask archive",
              "Complete",
              "#market",
            ],
            [
              "◎",
              "Strategy research",
              "Five-minute replay rules",
              "Complete",
              "#laboratory",
            ],
            [
              "▥",
              "Backtest",
              `${run.trades} simulated trades`,
              "Complete",
              "#backtest-results",
            ],
            [
              "↔",
              "Fill reconciliation",
              "Broker order and deal evidence",
              "Pending",
              "#activity",
            ],
          ].map(([icon, label, detail, status, href], index) => (
            <a
              key={label}
              href={href}
              className="dashboard-list-row workflow-row"
              onClick={href === "#backtest-results" ? focusBacktest : undefined}
            >
              <span
                className={`activity-mark activity-mark-${index}`}
                aria-hidden="true"
              >
                {icon}
              </span>
              <span className="workflow-label">
                <strong>{label}</strong>
                <small>{detail}</small>
              </span>
              <span
                className={
                  status === "Complete"
                    ? "workflow-state complete"
                    : "workflow-state"
                }
              >
                {status}
              </span>
            </a>
          ))
        )}
      </section>
      <section className="collection research-card">
        <div className="section-heading">
          <h2>Research Memory</h2>
          <a href="#laboratory">View all →</a>
        </div>
        {[
          [
            databaseRun
              ? `Saved backtest #${databaseRun}`
              : "EURUSD M5 holdout",
            databaseRun ? "Report" : sessionDates,
            "#backtest-results",
          ],
          ["Strategy replays", "Research", "#laboratory"],
          ["Model studies", "Research", "#laboratory"],
          ["Risk assessments", "Risk", "#risk"],
        ].map(([label, detail, href]) => (
          <a
            key={label}
            href={href}
            className="dashboard-list-row"
            onClick={href === "#backtest-results" ? focusBacktest : undefined}
          >
            <span aria-hidden="true">▤</span>
            <span>{label}</span>
            <span>{detail}</span>
          </a>
        ))}
      </section>
    </div>
  );
}
