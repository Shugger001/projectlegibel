import { type MouseEvent, useState } from "react";
import { SavedBacktest, SavedBacktestPicker } from "./saved-backtest";

function focusBacktest(event: MouseEvent<HTMLAnchorElement>) {
  event.preventDefault();
  document.getElementById("backtest-results")?.focus();
}

export function ResearchDashboard() {
  const [savedRun, setSavedRun] = useState("");
  const weekTwo = savedRun === "week-two";
  const databaseRun = weekTwo ? "" : savedRun;
  const sessionDates = weekTwo ? "Nov 10–12, 2026" : "Nov 2–5, 2026";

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
            <p role="status">
              Hardcoded November P&amp;L is not shown. Conditional holdout
              windows stay not accepted. Open the strategy laboratory for locked
              inspections.
            </p>
            <dl className="replay-metrics">
              <div>
                <dt>Window</dt>
                <dd>EURUSD M5 · {sessionDates} UTC</dd>
              </div>
              <div>
                <dt>P&amp;L</dt>
                <dd>Not returned</dd>
              </div>
              <div>
                <dt>Acceptance</dt>
                <dd>Not accepted</dd>
              </div>
            </dl>
            <p className="replay-caption">
              <a href="#laboratory">Strategy laboratory →</a>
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
              "Unverified",
              "#market",
            ],
            [
              "◎",
              "Strategy research",
              "Five-minute replay rules",
              "Research only",
              "#laboratory",
            ],
            [
              "▥",
              "Backtest",
              "Conditional holdout not accepted",
              "Not accepted",
              "#laboratory",
            ],
            [
              "↔",
              "Fill reconciliation",
              "Broker order and deal evidence",
              "Unverified",
              "#activity",
            ],
          ].map(([icon, label, detail, status, href], index) => (
            <a
              key={label}
              href={href}
              className="dashboard-list-row workflow-row"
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
              <span className="workflow-state">{status}</span>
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
            databaseRun ? "Report" : "Not accepted",
            databaseRun ? "#backtest-results" : "#laboratory",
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
