import { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  getJSON,
  parseHealth,
  parseView,
  type Health,
  type DashboardView,
} from "./api";
import { pages, pageFromHash } from "./catalog";
import {
  Collection,
  Configuration,
  Connections,
  UnavailableMetrics,
  RiskSafetyStatus,
} from "./components";
import { CalendarStatusPanel } from "./calendar";
import { BridgeStatusPanel } from "./bridge";
import { InventoryPanel } from "./inventory";
import { ReviewLogPanel } from "./review-log";
import { RuntimePanel } from "./runtime";
import { ResearchDashboard } from "./research-dashboard";
import { LiveReadinessPanel } from "./live-readiness";
import { ExternalStackPanel } from "./external-stack";
import { SocraticGrill } from "./socratic-grill";
import { IntentLedgerPanel } from "./intent-ledger";
import { EmpiricalReadinessPanel } from "./empirical-readiness";
import { OperatorReadinessPanel } from "./operator-readiness";
import { FillQualityPanel } from "./fill-quality";
import { DispatchFreezePanel } from "./dispatch-freeze";
import { CalendarFilesPanel } from "./calendar-files";
import { CommandChannelPanel } from "./command-channel";
import { HoldoutArchivesPanel } from "./holdout-archives";
import { ObservationProducersPanel } from "./observation-producers";
import { BrokerExportsPanel } from "./broker-exports";
import { TickDiagnosticsPanel } from "./tick-diagnostics";
import { ZipIntakesPanel } from "./zip-intakes";
import { ResearchSummariesPanel } from "./research-summaries";
import { EvidenceNeededPanel } from "./evidence-needed";
import { HoldoutProtocolsPanel } from "./holdout-protocols";
import { SessionSelectionPanel } from "./session-selection";
import { ReplayPreflightPanel } from "./replay-preflight";
import { QuoteAuditsPanel } from "./quote-audits";
import { ConditionalReplaysPanel } from "./conditional-replays";
import { BrokerNotesPanel } from "./broker-notes";
import { HistoricalContractsPanel } from "./historical-contracts";
import { VendorImportsPanel } from "./vendor-imports";
import { HoldoutResultsPanel } from "./holdout-results";
import { ReplayScriptsPanel } from "./replay-scripts";
import { ModelStudiesPanel } from "./model-studies";
import "./style.css";

const navigationIcons = {
  overview: "▦",
  market: "▥",
  calendar: "▤",
  activity: "↔",
  risk: "◇",
  laboratory: "◎",
  settings: "⚙",
  health: "♡",
} as const;

function App() {
  const [page, setPage] = useState(pageFromHash);
  const [revision, setRevision] = useState(0);
  const [health, setHealth] = useState<Health | null>(null);
  const [view, setView] = useState<DashboardView | null>(null);
  const [healthError, setHealthError] = useState("");
  const [dataError, setDataError] = useState("");
  const [loading, setLoading] = useState(true);
  const selected = pages.find((p) => p.id === page)!;
  useEffect(() => {
    const change = () => setPage(pageFromHash());
    window.addEventListener("hashchange", change);
    return () => window.removeEventListener("hashchange", change);
  }, []);
  useEffect(() => {
    const controller = new AbortController();
    setHealth(null);
    setView(null);
    setHealthError("");
    setDataError("");
    setLoading(true);
    const statusTask = getJSON("/health/ready", controller.signal, true)
      .then(parseHealth)
      .then((data) => {
        if (!controller.signal.aborted) setHealth(data);
      })
      .catch(() => {
        if (!controller.signal.aborted)
          setHealthError(
            "Cannot reach the backend. Start the API, then refresh.",
          );
      });
    const dataTask = getJSON(`/api/views/${page}`, controller.signal)
      .then(parseView)
      .then((data) => {
        if (data.view !== page) throw Error("Wrong view");
        if (!controller.signal.aborted) setView(data);
      })
      .catch(() => {
        if (!controller.signal.aborted)
          setDataError(
            "Stored data is unavailable. Check the database and migrations, then refresh.",
          );
      });
    void Promise.all([statusTask, dataTask]).finally(() => {
      if (!controller.signal.aborted) setLoading(false);
    });
    return () => controller.abort();
  }, [page, revision]);
  useEffect(() => {
    document.title = `${selected.label} · Legibel`;
  }, [selected]);
  // Do not render records from a previous page while its replacement request starts.
  const currentView = view?.view === page ? view : null;
  return (
    <div
      className={
        page === "overview" ? "workspace reference-dashboard" : "workspace"
      }
    >
      <a
        href="#content"
        className="skip-link"
        onClick={(e) => {
          e.preventDefault();
          document.getElementById("content")?.focus();
        }}
      >
        Skip to content
      </a>
      <aside className="sidebar">
        {page === "overview" && (
          <div className="window-controls" aria-hidden="true">
            <i />
            <i />
            <i />
          </div>
        )}
        <a href="#overview" className="brand">
          <span className="brand-mark" aria-hidden="true">
            ↗
          </span>
          Legibel
        </a>
        <nav aria-label="Main navigation">
          {pages.map((p) => (
            <a
              href={`#${p.id}`}
              key={p.id}
              aria-current={p.id === page ? "page" : undefined}
            >
              <span className="nav-icon" aria-hidden="true">
                {navigationIcons[p.id]}
              </span>
              <span>{p.id === "overview" ? "Dashboard" : p.label}</span>
            </a>
          ))}
        </nav>
        <div className="sidebar-note">
          <span className="indicator" />
          <strong>Execution locked</strong>
          <p>No order submission or live activation is available.</p>
        </div>
      </aside>
      <div className="main-column">
        <header className="topbar">
          {page === "overview" ? (
            <>
              <label className="dashboard-jump">
                <span className="sr-only">Go to a dashboard page</span>
                <span aria-hidden="true">⌕</span>
                <select
                  value=""
                  onChange={(event) => {
                    window.location.hash = event.target.value;
                  }}
                >
                  <option value="" disabled>
                    Search workspace
                  </option>
                  {pages
                    .filter((item) => item.id !== "overview")
                    .map((item) => (
                      <option key={item.id} value={item.id}>
                        {item.label}
                      </option>
                    ))}
                </select>
              </label>
              <span className="dashboard-mode">
                {health?.mode ?? "Mode unverified"}
              </span>
            </>
          ) : (
            <>
              <span>{selected.label}</span>
              <span className="tag">LOCAL WORKSPACE</span>
            </>
          )}
        </header>
        <main
          id="content"
          tabIndex={-1}
          aria-busy={loading}
          className={page === "overview" ? "dashboard-home" : undefined}
        >
          {page === "overview" && (
            <>
              <BridgeStatusPanel compact />
              <ResearchDashboard />
            </>
          )}
          <div className="title-row">
            <div>
              <h1>{page === "overview" ? "Dashboard" : selected.label}</h1>
              <p className="intro">{selected.intro}</p>
            </div>
            <button
              onClick={() => setRevision((n) => n + 1)}
              disabled={loading}
            >
              {loading ? "Refreshing…" : "Refresh status ↗"}
            </button>
          </div>
          <section className="safety" aria-label="Execution status">
            <span className="indicator" />
            <div>
              <strong>New entries blocked</strong>
              <p>
                Intent lifecycle is implemented. Dispatch is not armed. No
                broker orders can be placed from this dashboard.
              </p>
            </div>
            <span className="mode">{health?.mode ?? "Mode unverified"}</span>
          </section>
          <div className="check-status" role="status" aria-live="polite">
            {healthError ||
              (loading
                ? "Checking services and stored records…"
                : health
                  ? `Status checked ${new Date(health.checked_at).toLocaleString()} · ${Intl.DateTimeFormat().resolvedOptions().timeZone}. Connection status is a snapshot.`
                  : "No status received.")}
          </div>
          {(page === "overview" || page === "health") && (
            <Connections health={health} />
          )}
          {page === "overview" ? (
            <div className="dashboard-grid">
              <InventoryPanel />
              <ReviewLogPanel />
              <CalendarStatusPanel refreshToken={revision} compact />
            </div>
          ) : (
            <>
              {["health", "market"].includes(page) && <BridgeStatusPanel />}
              {["health", "activity"].includes(page) && <InventoryPanel />}
              {["health", "activity"].includes(page) && <ReviewLogPanel />}
              {page === "activity" && (
                <>
                  <IntentLedgerPanel refreshToken={revision} />
                  <FillQualityPanel refreshToken={revision} />
                </>
              )}
            </>
          )}
          {page === "health" && (
            <>
              <RuntimePanel />
              <CommandChannelPanel refreshToken={revision} />
              <DispatchFreezePanel refreshToken={revision} />
              <HoldoutArchivesPanel refreshToken={revision} />
              <OperatorReadinessPanel refreshToken={revision} />
              <LiveReadinessPanel refreshToken={revision} />
            </>
          )}
          {page === "market" && (
            <>
              <div className="notice">
                <strong>Market observation safety</strong>
                <p>
                  The demo panel shows only fresh broker observations. Stored
                  references below are not a live price feed or trading
                  approval.
                </p>
              </div>
              <ObservationProducersPanel refreshToken={revision} />
            </>
          )}
          {page === "calendar" && (
            <>
              <CalendarStatusPanel key={page} refreshToken={revision} />
              <CalendarFilesPanel refreshToken={revision} />
            </>
          )}
          {page === "risk" && (
            <>
              <UnavailableMetrics
                labels={["Daily loss usage", "Drawdown", "Open-position risk"]}
              />
              <RiskSafetyStatus key={currentView?.checked_at ?? "loading"} />
            </>
          )}
          {page === "health" && (
            <section className="collection">
              <div className="section-heading">
                <h2>Operational dependencies</h2>
              </div>
              <dl className="configuration">
                {[
                  [
                    "MT5 terminal",
                    "Unverified unless Windows telemetry is fresh",
                  ],
                  [
                    "Market-data freshness",
                    "Unavailable — no validated live feed",
                  ],
                  [
                    "Last reconciliation",
                    "UNVERIFIED — ticket matches are not approval",
                  ],
                  [
                    "Order intent lifecycle",
                    "Recorded in the database; dispatch remains unarmed",
                  ],
                ].map(([label, value]) => (
                  <div key={label}>
                    <dt>{label}</dt>
                    <dd>{value}</dd>
                  </div>
                ))}
              </dl>
            </section>
          )}
          {page === "settings" && (
            <ExternalStackPanel refreshToken={revision} />
          )}
          {(page === "settings" || page === "risk") && currentView && (
            <Configuration values={currentView.configuration} />
          )}
          {dataError && (
            <div role="alert" className="data-error">
              <strong>Records could not be loaded.</strong>
              <p>{dataError}</p>
              <a href="#health">Review system health ↗</a>
            </div>
          )}
          {currentView &&
            Object.entries(currentView.collections).map(([name, data]) => (
              <Collection
                key={`${page}-${name}-${currentView.checked_at}`}
                name={name}
                initial={data}
              />
            ))}
          {loading && !currentView && (
            <p className="loading-records">Loading stored records…</p>
          )}
          {page === "laboratory" && (
            <>
              <OperatorReadinessPanel refreshToken={revision} />
              <SocraticGrill
                refreshToken={revision}
                onRecorded={() => setRevision((n) => n + 1)}
              />
              <EmpiricalReadinessPanel refreshToken={revision} />
              <ModelStudiesPanel refreshToken={revision} />
              <HoldoutArchivesPanel refreshToken={revision} />
              <HoldoutProtocolsPanel refreshToken={revision} />
              <HoldoutResultsPanel refreshToken={revision} />
              <ReplayScriptsPanel refreshToken={revision} />
              <BrokerExportsPanel refreshToken={revision} />
              <TickDiagnosticsPanel refreshToken={revision} />
              <ZipIntakesPanel refreshToken={revision} />
              <ResearchSummariesPanel refreshToken={revision} />
              <SessionSelectionPanel refreshToken={revision} />
              <ReplayPreflightPanel refreshToken={revision} />
              <QuoteAuditsPanel refreshToken={revision} />
              <ConditionalReplaysPanel refreshToken={revision} />
              <BrokerNotesPanel refreshToken={revision} />
              <HistoricalContractsPanel refreshToken={revision} />
              <VendorImportsPanel refreshToken={revision} />
              <EvidenceNeededPanel refreshToken={revision} />
              <LiveReadinessPanel refreshToken={revision} />
              <ExternalStackPanel refreshToken={revision} />
              <p className="research-note">
                Research objective: 70–80% win rate. No measured result supports
                this objective yet. Net expectancy, costs, drawdown and sample
                size must accompany future results. OpenBB, GS Quant, local
                skills and paper Alpaca cannot dispatch or unlock live trading.
              </p>
            </>
          )}
        </main>
        <footer>
          <span>
            Times shown in {Intl.DateTimeFormat().resolvedOptions().timeZone}
          </span>
        </footer>
      </div>
    </div>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
