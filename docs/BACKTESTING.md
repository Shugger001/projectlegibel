# Phase 6: backtesting and chronological validation

The offline research workflow is implemented: chronological splits, rolling walk-forward evaluation, slippage sensitivity, explicit final-test release, central risk evaluation, conservative execution and drawdown arithmetic, immutable artifacts, transactional experiment records and read-only report retrieval. It does not establish strategy profitability or confer trading permission. No genuine licensed dataset or authenticated historical news/contract evidence has been supplied, so empirical acceptance remains pending.

## Run an experiment

```sh
.venv/bin/python scripts/backtest_strategy.py --dataset DATASET_ID --start UTC_START --end UTC_END --config STRATEGY_JSON --economics CONTRACT_JSON --initial-balance AMOUNT --slippage PRICE_UNITS
```

Add `--plan PLAN_JSON` for the chronological workflow. Add `--release-test` only when the selected configuration and selection rationale have been frozen. The command never tunes from final-test results. Without this flag, the test interval is not evaluated. A fixed-rule baseline is evaluated; no learned model fitting is claimed.

The plan contains UTC `start`, `train_end`, `validation_end`, `end`; integer `embargo_seconds`, `holding_horizon_seconds`, `walk_training_seconds`, `walk_evaluation_seconds`, `walk_step_seconds`; `selected_configuration_sha256`; `selection_reason`; and optional decimal-string `slippage_multipliers` (default 1 and 2). The command requires plan/config/range agreement. Embargo must cover the strategy's declared maximum holding horizon. Windows are half-open. Walk-forward evaluation intervals do not overlap and remain entirely within the development period; each case starts with a fresh isolated gate and initial balance. This measures fixed-rule stability, not fitted-model walk-forward training.

A released TEST record freezes configuration and implementation identity for that dataset/test window. PostgreSQL advisory locks serialize releases and prevent a different frozen configuration or implementation from using the same holdout through this workflow. Repeating an identical experiment returns the existing record. This workflow guard is not an authorization boundary against a database administrator, relabeled datasets or manually altered research code. Final test results must not guide further tuning.

Only accepted, integrity-checked candle archives are read. The bounded kernel supports at most 10,000 candles per case, 100 complete walk-forward folds and 10 sensitivity multipliers. It rejects partial-candle boundaries, incomplete paired data, unordered candles and uncovered windows. The economics JSON requires `account_currency`, `tick_size`, `account_value_per_tick_per_lot`, `commission_per_lot_per_side`, `fixed_fee_per_side`, and `provenance`. Amounts must be decimal strings; no default broker economics are invented.

Exit 2 means research-only artifacts were recorded, whether blocked or conditional. Exit 1 means failure. There is no validated-profitability or live-activation success status.

## Historical evidence

Optional `--evidence PATH --evidence-sha256 EXACT_HASH` supplies a local archive. Omit both for the default blocked behavior. Archives are bounded to 25 MiB and 10,000 records. Their format declares version 1, dataset identity, strategy configuration hash, symbol, account reference and provenance. Each record contains UTC `available_at`, `valid_from`, `valid_until`, and complete historical account, contract, market, position, loss-baseline, optional news and optional strategy/model evidence.

Validity intervals must be sorted and nonoverlapping. Lookup returns evidence only inside its half-open interval and after its availability timestamp. Component observation/retrieval times cannot follow envelope availability. Source hashes detect content changes; they do not authenticate a broker, news vendor or license. Missing records, future availability and identity mismatches never become clearance.

Every entry goes through `CentralRiskGate` and the existing pure `evaluate_trade` function. Arbitrary approval callbacks are rejected. The gate checks balance, quotes, account and contract identity, currency conversion, commission, fees and slippage against simulation assumptions. Both entry and exit slippage must fit the central risk allowance. It neither rewrites observations nor manufactures verification/approval flags. Freshness, news restrictions, model validation, margin and stop/grid checks remain mandatory. Ordinary live snapshots are not automatically relabeled as BACKTEST evidence.

One gate belongs to one sequential case. Opening-day and historical-peak proofs must be supplied. Clock rewinds and same-day baseline resets are rejected, high-water marks persist, and daily/drawdown breaches latch. Simulated balances must match source evidence. Cashflows and nonempty external position books are unsupported. No live risk state, reservations, order requests, emergency stop or runtime mode is changed.

## Simulation and metrics

Signals consume only completed candles available at decision time. Entry is no earlier than the following candle open. BUY enters at ASK and closes at BID; SELL enters at BID and closes at ASK. Spread is paid through these executable sides, with explicit adverse slippage and commission/fixed fees on both sides. Stop gaps use adverse opens, ambiguous stop/target candles choose the stop, and favorable target gaps are capped at the target. Holding-horizon and dataset/window-end positions are closed explicitly. Protective exits use candle-close bookkeeping timestamps, not inferred tick timestamps.

Reports distinguish closed-equity drawdown from a conservative candle-envelope drawdown. The envelope marks a position at the adverse executable candle extreme, including estimated round-trip costs, and latches central daily/drawdown stops even if the candle later recovers. Its extreme can occur after a protective exit, so it can overstate exposure. It cannot reconstruct exact tick ordering or true intratrade maximum drawdown.

Net summaries include profit, commission, win rate, expectancy, profit factor and ending balance. Empty samples have unavailable ratios; profit factor is unavailable without losses. Closed-trade Sharpe, Sortino, average win/loss, consecutive losses, exposure and trade frequency can be computed from the same sample. They are not annualized significance and are not broker-verified results. Missing evidence withholds financial summaries rather than presenting zero profit as a result. Slippage sensitivity increases the accounting assumption and must still pass risk bounds; an unsupported stress case is reported blocked. Mixed currencies and overlapping trades cannot be aggregated. Sample kind (in-sample, out-of-sample, holdout, demo observation, live) must be declared; simulated results cannot be labeled broker-verified.

This version supports constant linear account-currency tick economics and explicit per-trade fees. Funding/rollover, changing conversion rates, nonlinear contracts, latency/tick replay, portfolio correlation and exact intrabar execution are outside the supported model; experiments requiring them are not validated by this engine. Conditional candle results cannot establish broker execution quality or authorize deployment.

## Records and API

Artifacts under `.local/backtests` contain exact inputs, source/evidence hashes, implementation hashes, plan, case label, supplied evidence, risk policy, verdicts, trades and restrictions. Content-addressed files are published atomically and checked on repeated saves. PostgreSQL stores each case in `backtest_runs` with an audit record, idempotency identity and explicit `RESEARCH_BLOCKED` or `CONDITIONAL_RESEARCH` status. Writes are transactional; failed writes cannot become successful experiments. An orphan immutable file after a failed database transaction is not a recorded successful run.

The existing Laboratory backtest collection lists those records. Optional frozen DRAFT model comparison is documented in [Machine learning](MACHINE_LEARNING.md); model-filtered cases are separately recorded and cannot supply rule-only training labels. `GET /api/research/backtests/{run_id}/report` retrieves their inputs and report read-only. Unknown records return 404; invalid/unavailable reports return 503. Conditional summaries are not promoted into approved performance-metric records. All reports and API envelopes remain execution-ineligible.

## Acceptance

Software verification uses explicitly synthetic TEST_ONLY fixtures and a real isolated PostgreSQL database. It covers chronology, embargo, unavailable/future inputs, both trade directions, costs, gaps, ambiguous exits, gate binding, missing news, loss latches, evidence integrity, holdout freeze, persistence/idempotency and read-only retrieval. Run `.venv/bin/python scripts/verify.py` for the full checks.

Empirical acceptance requires licensed historical bid/ask data, trustworthy historical contract/calendar/model evidence, an appropriate supported economic model, a frozen plan and reviewed out-of-sample results. These external inputs are absent. Consequently no genuine financial backtest, profitability, independently validated strategy or completed empirical acceptance is claimed. `.venv/bin/python scripts/empirical_readiness.py` and `GET /api/research/empirical-readiness` print that blocked checklist without filling missing fields. Owner `.present` markers are review-ready only; they are not acceptance. Trading remains LIVE_LOCKED with emergency stop engaged.
