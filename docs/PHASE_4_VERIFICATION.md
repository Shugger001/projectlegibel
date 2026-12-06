# Phase 4 implementation and outstanding evaluation — 2026-11-03

## Implemented and tested

- Generic typed strategy interface, immutable baseline configuration, research context/candidate contracts and pure baseline technical rules.
- Documented hypothesis, eligibility, SMA trend/slope, prior-bar breakout, simple ATR, spread/volatility/freshness/session filters, proposed protective prices and declared expiry/holding/exposure limits.
- Explainable BUY/SELL technical candidates with execution eligibility fixed false and mandatory unresolved risk/news/model/quote/exposure restrictions.
- Point-in-time historical replay with bounded inclusive decision windows, delayed-arrival gating, implementation/config/dataset identity and no look-ahead into future candles.
- DRAFT registration, replay/evaluation persistence, explicit BACKTEST signal provenance, per-signal source references and atomic audit/failure behavior.
- Migration 0004_strategy, local registration/replay commands and read-only report endpoints; laboratory collections for replay counts and decision traces.

The final verifier passed **92 Python tests and 5 frontend tests**, plus lint/format/strict Python typing, dependency consistency, frontend formatting, TypeScript and production build.

New unit tests cover direction, bid/ask reference side, protective prices, declared deadlines, warm-up, flat/no-entry conditions, exclusion of current high from breakout threshold, future/delayed/incomplete candles, gaps, duplicate ordering, stale data, spread, volatility, session, symbol/basis restrictions, configuration identity and refusal to enable execution.

Real PostgreSQL tests cover deterministic replay/persistence, immutable DRAFT registration, duplicate retries, source availability provenance, no orders or financial metrics, delayed data, effect of future data changes on earlier decisions, bounded/invalid windows, read-only API reports and rollback of all research evidence on injected failure. Synthetic TEST_ONLY fixtures remain confined to the test database and temporary archives.

The default research configuration was registered in development as a real code/configuration draft, not as performance data or an approved strategy. No development replay or market dataset was fabricated. Browser verification confirmed readiness HTTP 200, no data-loading alerts, LIVE_LOCKED and exactly one DRAFT baseline version in the laboratory; replay, evaluation, model, financial-backtest and metric collections remained empty.

## Not completed or claimed

Real-market historical backtests and measured baseline performance are blocked because no genuine historical dataset has been supplied/imported. Financial execution simulation also awaits risk, news, account/contract specifications and transaction-cost validation. Candidate replay is explicitly not a substitute for that backtest. No strategy has passed independent trading validation, no model is activated, no broker is connected and no order can execute.

Maximum holding time and exposure are declared strategy requirements; they are not implemented position-management controls in this phase. Broker tick/stop validation, sizing, loss limits, kill switch, fills/reconciliation and costs remain required before demo execution. The next implementation phase is the independent risk manager.
