export const pages = [
  {
    id: "overview",
    label: "Overview",
    title: "Your trading environment.",
    intro: "Account observations, system events and operational readiness.",
  },
  {
    id: "market",
    label: "Market monitor",
    title: "Observe before acting.",
    intro: "Broker instruments, market-data provenance and explained signals.",
  },
  {
    id: "calendar",
    label: "Economic calendar",
    title: "Know what is ahead.",
    intro: "Economic releases, source freshness and currency relevance.",
  },
  {
    id: "activity",
    label: "Trading activity",
    title: "Every decision leaves a record.",
    intro: "Signals, risk decisions and execution records stay separate.",
  },
  {
    id: "risk",
    label: "Risk management",
    title: "Capital preservation first.",
    intro: "Configured limits, recorded assessments and active restrictions.",
  },
  {
    id: "laboratory",
    label: "Strategy laboratory",
    title: "Evidence before conviction.",
    intro: "Versioned strategies, models and reproducible research.",
  },
  {
    id: "settings",
    label: "Settings",
    title: "Configuration, with context.",
    intro: "Read-only configuration and a history of authorized changes.",
  },
  {
    id: "health",
    label: "System health",
    title: "Readiness before execution.",
    intro: "Connection checks and recorded system events.",
  },
] as const;
export type PageId = (typeof pages)[number]["id"];
export function pageFromHash(): PageId {
  const id = location.hash.slice(1);
  return pages.find((p) => p.id === id)?.id ?? "overview";
}
export type CollectionSpec = {
  title: string;
  empty: string;
  detail: string;
  columns: [string, string][];
};
export const collections: Record<string, CollectionSpec> = {
  loss_states: {
    title: "Persisted loss controls",
    empty: "No verified account loss state recorded.",
    detail:
      "UTC day-opening equity, verified cash flows and the independent adjusted-equity high-water mark survive restarts. Breach latches cannot be cleared by an equity recovery.",
    columns: [
      ["id", "Account state ID"],
      ["currency", "Currency"],
      ["mode", "Mode"],
      ["day_utc", "UTC day"],
      ["opening_equity", "Opening equity"],
      ["peak_adjusted_equity", "Adjusted peak"],
      ["daily_latched", "Daily limit latched"],
      ["drawdown_latched", "Drawdown latched"],
      ["last_observed_at", "Last observation"],
    ],
  },
  reservations: {
    title: "Pending risk reservations",
    empty: "No risk capacity reserved.",
    detail:
      "Approved dimensions reserve intended loss and margin until verified reconciliation. Expiry, restart and duplicate retries do not free capacity automatically. These records are not broker orders.",
    columns: [
      ["assessment_id", "Assessment ID"],
      ["account_state_id", "Account state ID"],
      ["signal_id", "Signal ID"],
      ["intended_loss", "Intended loss (account currency)"],
      ["margin_required", "Margin reserved"],
      ["control_generation", "Safety generation"],
    ],
  },
  replays: {
    title: "Technical strategy replays",
    empty: "No historical strategy replays recorded.",
    detail:
      "Technical decisions only. Candidate counts are not trades, wins or evidence of profitability. Financial backtests remain blocked until risk, news and execution costs are validated.",
    columns: [
      ["id", "Replay ID"],
      ["dataset_id", "Dataset ID"],
      ["strategy_version_id", "Strategy version ID"],
      ["started_at", "Decision from"],
      ["ended_at", "Decision through"],
      ["evaluated_count", "Decisions"],
      ["candidate_count", "Technical candidates"],
      ["no_setup_count", "No setup"],
      ["ineligible_count", "Ineligible"],
      ["status", "Status"],
    ],
  },
  evaluations: {
    title: "Strategy decision traces",
    empty: "No strategy evaluations recorded.",
    detail:
      "Each trace preserves its decision time, source sequences and explanation. Technical candidates have no risk or news approval and cannot execute.",
    columns: [
      ["replay_id", "Replay ID"],
      ["decision_at", "Decision time"],
      ["outcome", "Technical result"],
      ["reason_codes", "Reasons"],
      ["indicators", "Indicators"],
      ["input_sequences", "Source sequences"],
      ["signal_id", "Research signal ID"],
    ],
  },
  datasets: {
    title: "Historical dataset imports",
    empty: "No historical datasets imported.",
    detail:
      "Local imports retain source hashes and validation evidence. Accepted means structural checks passed, not broker verification or live eligibility. Rejected files are quarantined without usable observations.",
    columns: [
      ["id", "Dataset ID"],
      ["source", "Source"],
      ["symbol", "Symbol"],
      ["kind", "Type"],
      ["price_basis", "Price basis"],
      ["timeframe", "Timeframe"],
      ["period_start", "Data from"],
      ["period_end", "Data to"],
      ["validation_status", "Validation"],
      ["row_count", "Parsed rows"],
      ["error_count", "Errors"],
      ["issue_codes", "Reason codes"],
    ],
  },
  accounts: {
    title: "Stored account observations",
    empty: "No account snapshots recorded.",
    detail:
      "Historical observations only. Currency, mode and observation time belong to each record; these do not verify a current broker connection.",
    columns: [
      ["mode", "Mode"],
      ["currency", "Currency"],
      ["balance", "Balance"],
      ["equity", "Equity"],
      ["free_margin", "Free margin"],
      ["source", "Source"],
      ["observed_at", "Observed"],
    ],
  },
  instruments: {
    title: "Broker instruments",
    empty: "No broker instrument specifications received.",
    detail:
      "Tradable symbols and contract specifications must come from the connected account. No currency pairs are assumed available.",
    columns: [
      ["symbol", "Symbol"],
      ["base_currency", "Base"],
      ["quote_currency", "Quote"],
      ["tick_size", "Tick size"],
      ["tick_value", "Tick value"],
      ["account_currency", "Account currency"],
      ["volume_step", "Volume step"],
      ["observed_at", "Observed"],
    ],
  },
  market_data: {
    title: "Market-data references",
    empty: "No validated market data recorded.",
    detail:
      "Bid, ask, mid-price and tick sources remain distinct. Historical imports are validated locally. Live price feeds still require the verified Windows bridge.",
    columns: [
      ["symbol", "Symbol"],
      ["source", "Source"],
      ["timeframe", "Timeframe"],
      ["price_basis", "Price basis"],
      ["historical", "Historical"],
      ["completed", "Completed"],
      ["available_at", "Available since"],
    ],
  },
  signals: {
    title: "Trading signals",
    empty: "No signals generated.",
    detail:
      "Signals require versioned strategy rules and decision-time data. A signal is not an approved order.",
    columns: [
      ["symbol", "Symbol"],
      ["direction", "Direction"],
      ["origin_mode", "Origin mode"],
      ["input_available_at", "Inputs available"],
      ["strategy_version_id", "Strategy version ID"],
      ["decision_at", "Decision time"],
      ["stop_loss", "Stop loss"],
      ["take_profit", "Take profit"],
      ["explanation", "Explanation"],
    ],
  },
  news: {
    title: "Calendar records",
    empty: "No economic events imported.",
    detail:
      "New entries remain blocked. A stored event does not verify provider coverage or lift restrictions. Null forecasts and actuals remain unavailable; timestamps use your browser time zone. Revisions are separate records.",
    columns: [
      ["title", "Event"],
      ["currency", "Currency"],
      ["impact", "Impact"],
      ["scheduled_at", "Scheduled"],
      ["forecast", "Forecast"],
      ["previous", "Previous"],
      ["actual", "Actual"],
      ["release_status", "Release state"],
      ["source", "Source"],
      ["revision", "Revision"],
      ["retrieved_at", "Retrieved"],
      ["valid_until", "Freshness deadline"],
      ["validation_status", "Validation"],
    ],
  },
  risk: {
    title: "Risk assessments",
    empty: "No risk assessments recorded.",
    detail:
      "Stored assessments are evidence, not executable approval tokens. The independent risk engine is implemented. Broker, news and model validation remain mandatory before any execution integration.",
    columns: [
      ["signal_id", "Signal ID"],
      ["approved", "Recorded approval"],
      ["configuration_version", "Config version"],
      ["intended_loss", "Intended loss (account currency)"],
      ["approved_volume", "Volume"],
      ["explanation", "Explanation"],
      ["expires_at", "Expires"],
    ],
  },
  orders: {
    title: "Order requests",
    empty: "No orders requested.",
    detail:
      "Paper, demo and live records retain their own mode. No request can execute through this dashboard.",
    columns: [
      ["command_id", "Command ID"],
      ["mode", "Mode"],
      ["symbol", "Symbol"],
      ["state", "State"],
      ["risk_assessment_id", "Risk assessment ID"],
      ["requested_at", "Requested"],
    ],
  },
  executions: {
    title: "Broker execution reports",
    empty: "No broker responses received.",
    detail:
      "Actual fill prices, fees and broker identifiers appear only in recorded execution responses.",
    columns: [
      ["trade_request_id", "Request ID"],
      ["state", "State"],
      ["broker_return_code", "Return code"],
      ["broker_order_id", "Broker order ID"],
      ["fill_price", "Fill price"],
      ["filled_volume", "Filled volume"],
      ["fees", "Fees (account currency)"],
      ["response_at", "Response time"],
    ],
  },
  positions: {
    title: "Stored position observations",
    empty: "No position snapshots recorded.",
    detail:
      "Snapshots do not establish currently open positions. The account snapshot ID supplies the mode and account-currency context.",
    columns: [
      ["account_snapshot_id", "Account snapshot ID"],
      ["broker_position_id", "Broker position ID"],
      ["symbol", "Symbol"],
      ["direction", "Direction"],
      ["volume", "Volume"],
      ["stop_loss", "Stop loss"],
      ["unrealized_pnl", "Unrealized P&L (account currency)"],
      ["observed_at", "Observed"],
    ],
  },
  closed_trades: {
    title: "Closed-trade records",
    empty: "No closed trades recorded.",
    detail:
      "Fees and net P&L remain tied to the original request and account; results are not combined across currencies or modes.",
    columns: [
      ["trade_request_id", "Request ID"],
      ["broker_position_id", "Position ID"],
      ["net_pnl", "Net P&L (account currency)"],
      ["fees", "Fees (account currency)"],
      ["opened_at", "Opened"],
      ["closed_at", "Closed"],
    ],
  },
  transitions: {
    title: "Order lifecycle history",
    empty: "No order transitions recorded.",
    detail:
      "Transitions are enforced by the execution framework. Ambiguous outcomes freeze new entries and never retry. Broker reconciliation remains UNVERIFIED.",
    columns: [
      ["trade_request_id", "Request ID"],
      ["from_state", "From"],
      ["to_state", "To"],
      ["reason", "Reason"],
      ["observed_at", "Observed"],
    ],
  },
  strategies: {
    title: "Strategy versions",
    empty: "No strategy versions registered.",
    detail:
      "No profitable baseline is assumed. Each future strategy must document its hypothesis and validation evidence.",
    columns: [
      ["strategy_id", "Strategy"],
      ["version", "Version"],
      ["hypothesis", "Hypothesis"],
      ["validation_status", "Validation"],
    ],
  },
  models: {
    title: "Model versions",
    empty: "No models registered or approved.",
    detail:
      "Offline evaluation and explicit approval are required before inference may gate a trading setup.",
    columns: [
      ["model_id", "Model"],
      ["version", "Version"],
      ["prediction_target", "Prediction target"],
      ["validation_status", "Validation"],
    ],
  },
  backtests: {
    title: "Backtest runs",
    empty: "No backtests executed.",
    detail:
      "No win-rate or profitability evidence exists. Future runs must retain dataset identity, costs and chronological evaluation split.",
    columns: [
      ["id", "Run ID"],
      ["strategy_version_id", "Strategy version ID"],
      ["evaluation_split", "Evaluation split"],
      ["started_at", "Data from"],
      ["ended_at", "Data to"],
      ["cost_assumptions", "Cost assumptions"],
      ["status", "Status"],
    ],
  },
  metrics: {
    title: "Measured results",
    empty: "No performance metrics calculated.",
    detail:
      "A 70–80% win rate remains an aspirational research objective. Every measured value requires a run, evaluation split, segment and sample size.",
    columns: [
      ["backtest_run_id", "Run ID"],
      ["name", "Metric"],
      ["value", "Value"],
      ["unit", "Unit"],
      ["sample_count", "Sample count"],
      ["segment", "Segment"],
    ],
  },
  events: {
    title: "System events",
    empty: "No system events persisted.",
    detail:
      "Only recorded database events appear here. Process logs remain in the API terminal; uptime and restart history are not inferred.",
    columns: [
      ["code", "Event"],
      ["message", "Message"],
      ["created_at", "Recorded"],
    ],
  },
  audit: {
    title: "Configuration audit",
    empty: "No authorized changes recorded.",
    detail:
      "Configuration editing is unavailable until authentication, confirmation and transactional auditing are implemented.",
    columns: [
      ["actor", "Actor"],
      ["action", "Action"],
      ["target", "Target"],
      ["explanation", "Explanation"],
      ["created_at", "Recorded"],
    ],
  },
};
