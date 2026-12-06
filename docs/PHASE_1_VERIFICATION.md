# Phase 1 evidence — 2026-11-03

## Implemented

- FastAPI application factory with liveness and PostgreSQL/migration readiness.
- Validated configuration, secret-wrapped database URL, localhost default, 1% intended trade-risk and 3% daily-loss defaults. Configuration refuses higher values in this foundation and cannot accept LIVE_ENABLED. Actual risk calculations/enforcement belong to Phase 5 and are not implemented.
- SQLAlchemy system-event model and first Alembic migration. Full trading/account/configuration persistence belongs to Phase 2.
- Structured UTC application events with an event-code allowlist; arbitrary error messages and exception text are not logged. Database connection/query parameters are hidden in SQLAlchemy logging. CLI migration diagnostics are developer-facing, not an API response.
- Project-owned PostgreSQL cluster with no TCP listener and separate dev/test databases and roles.
- React/TypeScript/Vite/Tailwind status screen, connection refresh, five-second frontend request timeout and honest unavailable states. No market/account metrics or simulated fills.
- Exact dependency lock files, environment template, Git ignore/line-ending configuration, verification and database scripts.

## Observed verification

- Initial migration applied to development PostgreSQL.
- Fourteen tests passed, including real PostgreSQL migration, durable insert/read, Alembic schema drift check, and API readiness. Unit tests also cover invalid/missing configuration, refusal of live-enabled mode, database errors, log redaction, and absence of an order endpoint.
- Final verifier passed: 14 tests, Python lint/format/type checks, dependency consistency, frontend formatting, strict TypeScript and production build.
- Browser loaded http://127.0.0.1:5173/ and received HTTP 200 through the Vite proxy from the actual API/database. The screen showed LIVE_LOCKED, backend responding, database connected, bridge unavailable, calendar unavailable and new entries blocked.
- Stopped only the project-owned database. Browser refresh and direct browser fetch observed HTTP 503 and database unavailable; trading eligibility remained false. Restarted it and observed readiness recover without changing the locked mode.
- Desktop and 390-pixel mobile viewport inspected; no horizontal overflow detected.
- Stopped the API while keeping Vite running. The dashboard cleared the previous connection snapshot, showed a backend-unreachable message and changed its mode label to unverified.

## Limits

This is a tested foundation, not a functioning trading system. There is no strategy engine, risk approval implementation, market-data feed, calendar provider, trained model, backtest, Windows bridge, verified Exness connection or execution path. No profitability/win-rate evidence exists. Full authenticated settings/actions, durable trading lifecycle/reconciliation and emergency-stop controls must be implemented in their phases before execution is possible.

The small readiness screen intentionally excludes the full dashboard pages planned for Phase 2. Its connection status is a manual snapshot with a visible check timestamp. Production deployment, Windows compatibility, historical data rights, calendar permissions and VM capacity remain unresolved as described in the feasibility report.
