# Independent risk manager — Phase 5

The risk engine evaluates trusted, validated input evidence and persists its decision before any future execution integration may consume it. It does not call strategy inference, create broker orders or enable trading. The production-capable mode remains LIVE_LOCKED, and the global emergency stop initializes engaged.

## Authority and operating boundary

`services/risk_engine/evaluation.py:evaluate_trade` is the centralized pure evaluator. It returns an explicit approval/rejection, machine-readable reasons, explanation, bound evidence hash, expiry and exact sizing dimensions when approved. `PersistentRiskManager.assess` adds database evidence checks, durable loss state, pending reservations, deduplication, serialization and audit. Failure to persist raises RiskStateUnavailable; no successful approval may be used.

All Phase 5 verdicts retain execution_eligible=false. Risk approval means that intended dimensions passed the risk checks under supplied trusted evidence; it is not a broker command, fill, activation or signed bridge authorization. No HTTP risk-approval or resume endpoint exists. Strategy and model validation are cross-checked against persisted APPROVED versions, not accepted from a frontend claim. The current baseline remains DRAFT and no model is approved.

Evidence objects are internal adapter contracts. Broker truth, cash-flow proofs, calendar coverage and validation must come from authenticated, reviewed producers in later phases. Setting a Python field named verified does not independently authenticate a broker or news provider. None of those real producers is connected yet. Missing evidence rejects entries; no mocked provider is installed in development.

## Initial policy

- Intended per-trade ceiling: 1% of current equity.
- UTC daily loss ceiling: 3% of verified day-opening equity.
- Independent drawdown ceiling: 10% by the existing default configuration.
- Aggregate open/pending intended-risk ceiling: 3% of equity; maximum concurrent open/pending entries: one by default.
- Account/position freshness: 10 seconds; quote freshness: 2 seconds; contract specifications: 1 hour; calendar retrieval: 15 minutes; signal/order age: 10 seconds.
- Initial research parameters: maximum spread 30 broker ticks and adverse slippage allowance 2 broker ticks. These are explicit test defaults, not universal broker settings. Actual broker specifications and strategy-specific evidence remain required.

Policy schema refuses per-trade or daily ceilings above the initial 1%/3%, invalid/non-finite values and unsupported loss-recovery sizing. No automatic change to risk settings, martingale, grid or doubling exists. Maximum intended risk is not a maximum possible realized loss: gaps, actual slippage, costs and failure of protective execution can exceed a planned amount.

## Validated inputs and sizing

Each proposed entry has an internal command UUID, persisted signal ID, account/mode, exact source symbol, side, entry reference, required stop/target, creation/expiry and fixed-fractional sizing method. Persisted signal fields must match and must be fresh/available. Currency identity, account permissions, marked equity, reconciled positions, protected stops, source symbol, quote quality/session/volatility, independently validated strategy/model and relevant fresh news clearance are all mandatory.

The contract must provide broker-reported tick size, **loss** tick value and currency, contract size, quantity limits/step, minimum-stop distance, conservative margin upper bound and verified costs. Tick value is per broker lot; contract size is not multiplied into it a second time. When the loss tick value is in another currency, a positive, verified, fresh conversion to account currency is required. Margin, fees and position intended-loss evidence must already be in that account's units/currency, including any broker cent-account denomination.

Only verified linear tick-loss and conservative per-lot margin bounds are supported initially. If that assumption cannot be established, reject instead of assuming proportionality. The future Windows adapter must compare against documented broker calculations where needed; none has been verified yet.

For a BUY, size against the worse of requested entry/current ask plus adverse slippage ticks; SELL uses the worse requested/current bid minus the allowance. Stop/target placement is checked against current executable sides, broker stop distance and tick grid. Tick values are never replaced with a universal pip value.

```text
loss_per_lot = abs(adverse_entry - stop) / tick_size
               × broker_loss_tick_value × verified_conversion
               + verified_round_trip_cost_per_lot
intended_loss = volume × loss_per_lot + verified_fixed_fee
```

Available risk is the minimum of per-trade budget, aggregate capacity, remaining daily-loss capacity and remaining drawdown capacity, after conservative open/pending intended-risk reservations. Available margin is current free margin minus pending margin reservations. Quantity is capped by both capacities and broker maximum, then rounded down to a broker-step multiple. Below-minimum or unverifiable quantity is rejected. Intended loss and reserved margin round upward at storage precision and must still fit their ceilings. Financial input binary floats, NaN and infinity are refused.

Pure unit-fixture arithmetic independently checks, for example, a 122-tick adverse stop distance at one account-currency unit per tick plus 7 per lot costs: 100 of budget produces 0.77 lots and 99.33 intended loss. Those are synthetic test values, not broker specifications or a recommended trade.

## Daily loss and drawdown

Current marked equity must already include realized P&L, unrealized P&L and booked costs; the engine does not subtract fees again. Cash-flow totals must be verified and anchored to a stable tracking epoch, excluding initial seed capital from subsequent cumulative flows.

```text
daily_loss = max(0, verified_opening_equity
                   + current_cumulative_cashflow - opening_cumulative_cashflow
                   - current_marked_equity)
adjusted_equity = current_equity - current_cumulative_cashflow
peak_adjusted_equity = max(persisted_peak, adjusted_equity)
drawdown_fraction = max(0, (peak_adjusted_equity - adjusted_equity)
                          / peak_adjusted_equity)
```

Deposits and withdrawals are neutralized by verified cumulative cash flow; they are not counted as strategy profit/loss. Opening equity, opening cash flow and historical high-water evidence are required before initializing an account. The current intraday equity is never silently used as the day's opening baseline. Day-opening proof is an internal trusted-source requirement; no manual baseline-setting endpoint exists.

The day resets at 00:00 UTC only after valid opening evidence for the new day arrives. Missing proof preserves the prior state and blocks entries. A same-day baseline rewrite, account/currency/mode/tracking-epoch discrepancy or a regressing snapshot is refused. Independent drawdown state and latch survive daily rollover.

Both thresholds latch at equality or above. Equity recovery and process restarts do not clear a latch. Valid new-day evidence may clear the previous day's daily latch; drawdown recovery and emergency-stop release require a future authorized revalidation procedure. There is no reset-loss-counter command. Threshold transitions persist a system event and audit, visible through stored state/events on dashboard refresh.

## Persistence, concurrency and freshness

Migration 0005_risk adds safety_control, risk_account_states, risk_reservations and bound risk-assessment fields. The singleton safety row is seeded engaged with INITIAL_SAFETY_LOCK. No account baseline, approval or financial observation is seeded.

Risk transactions lock global safety first, then the account state. They perform no network/model calls under these locks. This conservatively serializes pre-trade decisions and prevents concurrent approvals from consuming the same capacity. Account snapshots and approved strategy/model identities are checked against persisted records. Verdict/evidence/configuration, loss-state changes, assessment, reservation, event and audit commit together.

Duplicate command UUIDs and an existing account/signal reservation reject new approval. An identical retry never creates another reservation or order. Reservations do not disappear on expiry, restart, a lost response or application refresh. Verified broker reconciliation and reservation release are future execution-phase work. Open-position and pending-reservation risk may be counted conservatively twice until reconciliation identifies the overlap; uncertainty blocks excess risk rather than freeing it.

The bound hash covers order, policy, account, positions, quotes, contract/conversion, news, strategy/model, loss state, pending capacity, mode, clock and safety generation. Full typed evidence and policy are retained privately with the assessment. Verdict expiry is bounded by order/signal lifetime, quote/account/position/spec/conversion/news freshness and coverage, UTC midnight and a maximum five-second TTL. Database lock waiting advances the risk clock; it cannot freeze freshness checks. An approval whose evidence expires before final persistence is refused.

A future dispatcher must revalidate expiry, account/market/news state, reconciliation, reservations and current safety generation immediately before sending. These records are not yet cryptographically signed bridge commands, and no current component can submit them to MT5.

## Emergency stop and dashboard

The read-only risk page shows the actual durable emergency state and the exact local control command. Stop new-entry risk approvals using the trusted local macOS account that owns the project database:

```sh
.venv/bin/python scripts/risk_control.py engage --reason "Operator emergency stop"
```

This is an explicit, audited local safety operation. It does not close/modify positions or require ML availability. Repeated engage calls are idempotent; the default engaged state stays engaged. There is deliberately no resume, loss-reset or close-position action in Phase 5. Authenticated dashboard mutation and verified recovery workflows remain required before execution integration; the page does not present an inert browser control as functional.

Read current state:

```text
GET /api/risk/status
```

Database/schema/missing-safety failure returns 503 and blocks risk decisions. A failed stop command returns a failure exit code and does not claim its state was persisted. The separate database dependency independently fails closed. Killing the database is not a substitute for managing existing broker positions.

## Sources and verification limits

The implementation uses the following documented integration semantics for future adapter design:

- [MetaQuotes symbol properties](https://www.mql5.com/en/docs/constants/environment_state/marketinfoconstants): broker-specific tick/volume/contract properties.
- [order_calc_profit](https://www.mql5.com/en/docs/python_metatrader5/mt5ordercalcprofit_py): estimated operation result in account currency.
- [order_calc_margin](https://www.mql5.com/en/docs/python_metatrader5/mt5ordercalcmargin_py): account-currency margin estimate, without existing positions/pending orders automatically incorporated.

No MetaTrader package is imported on macOS, and no calculation response from a real terminal is claimed. No broker account, real equity, historical day-opening proof, calendar feed, model approval or actual order has been verified. Tests use clearly marked synthetic inputs and an isolated test database. Live execution remains locked and unavailable.

## Calendar-backed input producer

Use `services.news.approval.assess_with_calendar` for stored-calendar pre-trade assessments. It constructs provenance-bound, time-limited news evidence and rechecks the latest source import under the risk transaction. Direct news verification flags are trusted internal inputs, never browser approval claims. News expiry cannot cross the next relevant restriction boundary, and superseded/rejected refreshes block the decision. See [News intelligence](NEWS_INTELLIGENCE.md). No order submission or live activation is introduced.
