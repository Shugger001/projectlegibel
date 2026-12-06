# Phase 3 — historical data foundation

Implemented on 2026-11-03. The new local historical-data path is real and tested; no actual market dataset or broker integration is claimed.

## Implemented

- Strict Pydantic forex metadata, session/closure, UTC timestamp, candle/tick and validation-report contracts.
- Historical-provider protocol and bounded UTF-8 CSV adapter for BID/ASK/MID candles, paired BID_ASK candles and bid/ask ticks.
- Structural/coverage checks: missing data, duplicate/out-of-order timestamps, OHLC, crossed quotes, precision/non-finite values, completion, availability, session boundaries/DST, explicit closures, price/spread outliers and tick silence.
- Immutable source hashes, canonical manifest identity, artifact integrity checks, versioned reports and quarantined imports.
- PostgreSQL migration 0003_market_data, typed observation storage, atomic audit/events, retry/concurrency deduplication and failure rollback.
- Historical-reader interface and bounded read-only diagnostics/observation endpoints with decision-time gates. No live eligibility or order path.
- Local importer CLI and offline --validate-only path. No dependencies or vendors added.
- Market-monitor dataset collection and validation-report inspector, using the established dashboard components.

## Evidence

The final verifier passed **71 Python tests and 5 frontend tests** plus Python lint/format/strict typing, dependency consistency, frontend formatting/TypeScript and production build.

New tests cover exact price handling, all price bases, malformed CSV/metadata, future/naive/non-UTC timestamps, missing first/internal/final candles, incomplete candles, outliers/wicks, explicit closures/weekends, DST, bounded rows/issues, provider failure, missing/stale/future quotes, offline CLI operation without a database, accepted/rejected persistence, identical concurrent imports, audit deduplication, all-or-nothing rollback, artifact corruption and delayed observation availability. Existing domain migration roundtrip/drift tests also cover the new schema.

Synthetic fixtures are marked TEST_ONLY, isolated to legibel_test and temporary artifact directories, and cleaned from the database. No fixture was inserted into legibel_dev.

Browser verification of the running development API/market monitor confirmed readiness HTTP 200, LIVE_LOCKED, no data-loading alerts, and an honestly empty dataset collection. Populated-dataset diagnostics and observation behavior were verified through real PostgreSQL/API integration tests; no actual vendor export was tested. Earlier phase desktop/mobile layout checks remain documented separately.

## Remaining work

A licensed historical export with defensible availability and session metadata is required before evaluating a baseline strategy on real data. No performance, win rate, broker connectivity or execution capability has been established. Phase 4 can implement the baseline strategy against these interfaces, but measured historical results must wait for a genuine dataset. News, risk, ML, backtesting execution mechanics and Windows MT5 remain later phases; live execution stays locked.
