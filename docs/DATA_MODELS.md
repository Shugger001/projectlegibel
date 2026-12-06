# Domain storage contracts

Models live in `apps/api/models.py`. Alembic migrations own database changes. This schema is a foundation for later services; inserting a row never authorizes an order, activates a strategy/model, verifies a news provider or proves a broker connection.

## Observations and provenance

- `account_snapshots`: account reference (not credentials), source, mode, account currency, equity, balance, free margin, observation and availability times.
- `instrument_specs`: broker symbol, source, base/quote/account currencies, tick economics, contract size and broker quantity constraints at an observation time. Positive-value checks reject invalid dimensions.
- `market_data_references`: artifact identity, source, symbol, timeframe, bid/ask/mid/tick basis, historical/completed flags and observation/availability times. Actual tick/candle ingestion and structural validation are implemented in Phase 3; accepted historical sources are linked by hash.
- `news_events`: source event identity and revision, affected currency, scheduled UTC/original time, timezone, impact, separate forecast/previous/actual, release state, retrieval/deadline and validation state. Absence stays null. Source/event/revision uniqueness preserves corrections without silent overwrite. Stored deadlines are not provider coverage verification.

## Research

- `strategy_versions`: unique strategy/version, hypothesis, configuration and validation state. A status field is not an activation procedure.
- `model_versions`: unique model/version, strategy reference, artifact hash, prediction target and validation state.
- `backtest_runs`: strategy/model references, dataset hash, exact data interval, chronological evaluation split, configuration, cost assumptions and run status.
- `performance_metrics`: run, metric name/value/unit, segment and sample count. Undefined values remain null; no default performance estimates exist. Future experiment schemas must capture all reproducibility and evaluation details before a completed run can be claimed.

## Decisions and execution evidence

- `signals`: strategy/model/data references, symbol/side, decision time, candidate prices, explanation and reason codes. Strategy causality/price-side checks will be enforced in the strategy/risk contracts before execution; these rows alone do not prove validation.
- `risk_assessments`: signal/account snapshot, configuration version, recorded approval, reason codes, explanation, approved dimensions and expiry. Approved-value checks require positive dimensions. This is evidence storage, not a signed executable risk token.
- `trade_requests`: unique internal command ID and risk-assessment reference, mode, symbol, lifecycle state and request time. No dispatch endpoint exists.
- `order_transitions`: append-style lifecycle history with request reference, from/to states, reason and observation time. Allowed transitions/atomic writes remain work for the execution phase.
- `execution_reports`: request reference, separate broker order/deal identifiers, return code, state, nullable confirmed price/volume/fees and response/execution times. Null fill prices are never interpreted as fills.
- `position_snapshots`: account snapshot, broker position ID, symbol/side, positive quantity, protective stop, unrealized P&L and observation time. They are historical observations, not a list of currently verified positions.
- `closed_trades`: originating request, broker position reference, net P&L, fees and open/close times. Cross-account/currency/mode aggregation is deliberately absent.

## Operations

- `system_events`: event code, message and UTC creation time. Terminal logs are separate; runtime events are not automatically persisted yet.
- `audit_records`: actor, action, target, explanation and creation time. Future mutations must write their audit records transactionally and protect historical records from modification.
- `user_settings`: unique user reference and display-timezone preference. User authentication/selection and validated preference editing are not implemented. The current UI uses the browser timezone explicitly.

Financial columns use NUMERIC(24,10), with Decimal-only finite-value validation in ORM writes. Timestamps use TIMESTAMPTZ; aware Python datetimes are normalized to UTC. Foreign keys have no cascading delete that could silently erase trading evidence. Test fixtures are isolated, marked TEST_ONLY and removed in dependency order from `legibel_test`.

Constraints do not replace centralized risk evaluation, cross-record causality checks, data freshness validation, broker reconciliation or authenticated authorization. Those remain required in later phases.

## Historical ingestion (Phase 3)

`historical_datasets` records source identity, raw/canonical metadata hashes, validator version, parsed row/error counts, interval/basis and immutable validation evidence. Accepted files reference market_data_references; rejected files do not. `historical_candles` and `historical_ticks` hold accepted observations with per-dataset sequence/time uniqueness and availability timestamps. Typed prices remain exact Decimals; no automatic price basis conversion is performed. See MARKET_DATA.md for point-in-time reads, archive recovery, limits and licensing caveats.

## Strategy research (Phase 4)

`strategy_replays` records immutable dataset/configuration/implementation/window identity and technical outcome counts, without financial performance. `strategy_evaluations` records decision time, reasons, indicators, source sequences and any candidate signal. Signals now carry an explicit origin mode and input availability; legacy records remain UNSPECIFIED, while BACKTEST records require known inputs at/before decision time. Replay evidence never grants risk/news clearance or execution authority. See STRATEGY_DESIGN.md.

## Risk state and reservations (Phase 5)

`safety_control` is a singleton, initialized engaged with a monotonic safety generation. `risk_account_states` persists account/currency/mode/epoch identity, verified UTC day opening, adjusted-equity peak, daily/drawdown breach latches and last snapshot. `risk_reservations` binds approved intended loss and margin to an assessment/account/signal, with no automatic timeout release. Risk assessments now retain command uniqueness, full evidence/policy binding and structured verdicts; rejected missing-account assessments may have no account snapshot. No credentials are stored, and these records cannot authorize broker execution.

## Model studies (revision 0006_models)

`model_studies` records a unique dataset/test-window holdout key, exact reviewed-input and implementation hashes, UTC test interval, RESERVED/EVALUATED/FAILED state, optional immutable artifact identity, DRAFT report and bounded failure class. Database constraints enforce positive intervals and state/artifact/report coherence. Reservations survive evaluation failure/interruption. No row authorizes trading or promotes a ModelVersion. See the machine-learning workflow for final-test release semantics.

## Calendar imports (revision 0007_calendar)

`calendar_imports` records every local source attempt, received content hash, local import/retrieval timestamps, ACCEPTED/REJECTED status, bounded failure code and accepted snapshot JSON. State/payload coherence is constrained. `news_events` now preserves optional scheduled, known and released UTC timestamps plus explicit state verification. Existing revisions are semantically immutable; observation freshness can refresh only through a consistent accepted snapshot. No import row grants risk or execution permission.
