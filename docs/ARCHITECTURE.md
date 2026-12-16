# Proposed architecture

Phases 1–8 implement the API, persistence, dashboard, historical imports, baseline research, independent risk/safety, backtesting software, offline ML software and calendar policy. The execution framework records intents and authenticates demo command envelopes without arming the broker channel. Observation producers report whether Windows inventory and a stored calendar snapshot are currently fresh; they do not fetch a live news feed or place orders. A socratic research grill can pass without becoming dispatch permission. Licensed empirical evidence and live authorization remain unfinished. See PHASE_5_VERIFICATION.md, RISK_MANAGEMENT.md and EXECUTION_FRAMEWORK.md.

## Repository layout

Use the existing workspace as the monorepo root, without nesting a second repository:

```text
apps/api/                       FastAPI composition and authenticated routes
apps/dashboard/                 React, strict TypeScript, Vite, Tailwind
services/market_data/          historical CSV imports, quarantine and point-in-time reads
services/trading_engine/        versioned signal generation; no broker calls
services/risk_engine/           final pre-trade approval and sizing
services/news_intelligence/     providers, coverage, freshness, restrictions
services/ml_engine/             offline training and approved inference
services/backtesting/           reproducible chronological experiments
services/mt5_bridge/            Mac client, reconciliation, circuit breaker
packages/shared_schemas/        validated domain and protocol models
packages/strategy_interfaces/   shared strategy contracts
windows/mt5_execution_bridge/   separate Windows-only environment and adapter
database/migrations/           Alembic migrations
configs/development/           validated non-secret defaults
configs/testing/               isolated test settings
scripts/                       setup and verification utilities
tests/unit/
tests/integration/
tests/backtesting/
tests/security/
docs/
pyproject.toml
requirements.lock
.env.example
.gitignore
```

Start as a modular Python application with one API process and explicit module interfaces. Separate processes or cloud services can be introduced when needed; distribution is not required to enforce domain boundaries. PostgreSQL is the source of durable truth; migrations track schema changes. Only the Windows package may depend on MetaTrader5.

## Authority and state

Completed, time-valid market observations feed versioned strategies. Candidate signals pass the approved-model gate, mandatory news assessment, and independent risk evaluation. An approval must bind the command ID, account, mode, strategy/model/config versions, symbol, side, quantity, protective prices, expiry, and input snapshot IDs. Changing any field invalidates it.

Persist risk decisions and execution intent before dispatch. Database unavailability blocks dispatch. An independent bridge credential and account/mode allowlist restrict the Windows endpoint; a frontend session cannot mint approvals. Authenticate canonical command payloads, timestamps and nonces with replay protection, bounded request sizes, short expiries, durable command deduplication, and restricted networking. Final protocol design and security tests precede any executable bridge.

The bridge validates terminal identity, demo/live classification, permissions, current quotes, broker specifications, stops, quantity and margin. A timeout enters an ambiguous state requiring reconciliation, never blind resubmission. Broker order/deal/position IDs remain distinct. A crash after broker submission but before local acknowledgement must freeze new entries until broker history resolves the intent.

Loss of connectivity blocks entries. Existing broker-side protective orders remain in place; there is no automatic close-all on network loss. Recovery requires current account/market/calendar checks and successful reconciliation.

## Risk and operating modes

Use Decimal for monetary and quantity decisions, broker-reported tick economics, account-currency values, and volume-step rounding downward. Risk evaluation must include aggregate open exposure and margin, not only candidate size. Missing inputs reject the request.

Implemented Phase 5 daily-loss definition: UTC day-opening equity adjusted for external deposits/withdrawals, compared with current marked equity including booked fees and unrealized P&L. Persist the opening baseline and a breach latch; an intraday recovery does not clear the latch. Missing day-opening evidence or uncertain cash-flow classification blocks entries. Independent high-water-mark drawdown controls must not reset with the daily counter. Final implementation must test rollover, restart, cash flows, fees, and stale marks.

Keep BACKTEST, PAPER_SIMULATION, DEMO, LIVE_LOCKED and LIVE_ENABLED separate. Initial production-capable configuration defaults to LIVE_LOCKED. Phase 1 exposes no mode-unlock or execution endpoint. A future live authorization requires a separate reviewed procedure and explicit user action; environment variables cannot enable it.

## Delivery gates

Follow specification phases 1–11 in order. Phase 1 proves configuration validation, health/readiness semantics, PostgreSQL migrations, redacted structured logging, API tests and frontend communication. Phase 2 adds persisted models and empty-state pages. Phases 3–8 add validated data, baseline strategy, independently tested risk, reproducible backtesting, offline ML, and news checks. News remains a mandatory entry gate even before Phase 8; an absent provider means entries are blocked.

Phase 9 needs an actual supported Windows/MT5 demo environment. Phase 10 requires measured real demo executions, reconciliation, and failure recovery. Phase 11 reports evidence and unresolved defects while keeping live execution locked. Unit-test doubles are never reported as broker verification. A 70–80% win rate is a research objective, with no current evidence.
