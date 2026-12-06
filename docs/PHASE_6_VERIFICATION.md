# Phase 6 implementation and acceptance

Verified 7 November 2026. Software workflow delivered against the master specification's Phase 6 requirement: chronological validation, walk-forward testing, performance reporting and reproducible experiment records.

Implemented:

- UTC chronological TRAIN/VALIDATION/TEST windows with embargo at least the configured holding horizon.
- Rolling, nonoverlapping walk-forward evaluation entirely inside the development period. The baseline is a fixed rule strategy; no learned fitting is implied.
- Explicit final test release, frozen configuration and implementation identities, transactional PostgreSQL holdout locks, idempotent repeated records.
- Paired-side, next-candle simulation, conservative gaps and ambiguous exits, explicit costs and round-trip slippage coverage in central risk sizing.
- Shared central risk evaluation, point-in-time bounded evidence archives, no fabricated news/model/broker approvals, persistent per-case loss latches.
- Closed-equity metrics and separately labeled conservative candle-envelope drawdown, with unavailable financial summaries when evidence is missing.
- Slippage sensitivity cases with independent simulation state and central risk checks.
- Content-addressed, atomically published local artifacts including input/evidence/implementation hashes; transactional backtest and audit records.
- Existing Laboratory collection integration and read-only `GET /api/research/backtests/{run_id}/report`.

Verification completed:

- 189 Python tests passed, including real isolated PostgreSQL persistence, idempotency, frozen holdout configuration/implementation rejection and API report retrieval.
- Five dashboard tests passed.
- Ruff lint/format, strict application/service typing, dependency validation, dashboard formatting/typecheck and production build passed.
- Local dashboard and updated API restarted. Readiness returned ready/database connected, LIVE_LOCKED, trading_eligible false, bridge/calendar unavailable.
- No development market dataset, financial performance record or broker order was fabricated to demonstrate the software. Test inputs are explicitly synthetic TEST_ONLY fixtures.

Empirical acceptance remains pending. No licensed historical dataset or trustworthy historical calendar/contract/model approval evidence is available. Hash pinning establishes content integrity, not external authenticity. The supported economic model is constant linear tick value with explicit trade fees; funding, variable conversion and exact tick ordering require a different validated model/data source. Candle-envelope drawdown is conservative and is not exact tick drawdown. No genuine historical profitability, independent strategy validation, broker execution quality or live readiness is claimed.

See [Backtesting workflow](BACKTESTING.md) for commands, plan/evidence formats, safeguards and supported scope. Phase 6 software delivery does not waive these empirical acceptance conditions or the later model/news/bridge phases. Trading remains locked.
