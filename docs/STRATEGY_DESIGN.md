# Baseline scalper — code version 1.0.0

This is an unvalidated research hypothesis, not an approved strategy or profitability claim. A tested draft implementation is registered in the local strategy laboratory. No real-market dataset has been imported, so no historical performance result exists.

## Hypothesis and scope

A completed-candle breakout in the direction of an established moving-average trend may continue over a short holding horizon. The initial implementation uses trend, breakout and ATR-based volatility/exit definitions so the hypothesis can later be compared with cost-aware baselines. No RSI, news prediction or additional indicator is added without an independently testable reason.

The pure `BaselineScalper.evaluate` method implements the generic `Strategy[Context, Decision]` protocol. It has no database, broker, ML, risk-approval or news-provider calls. It returns CANDIDATE, NO_SETUP or INELIGIBLE with machine-readable reason codes and an explanation. Candidate means a technical proposal only; execution eligibility is always false.

## Eligibility and defaults

The complete configuration is pinned in `configs/development/baseline_scalper.json`. Its EURUSD symbol is a research allowlist entry, not confirmation that any broker account offers that spelling. Use the exact imported source symbol, including suffixes. A revised configuration gets a separate configuration hash; existing strategy versions cannot silently change content.

- Default eligible timeframes: M1 and M5; M15 is supported when explicitly configured. The timeframe must match the imported manifest.
- Paired BID_ASK candles are mandatory. Midpoint or single-sided data cannot supply an assumed executable side or spread.
- Fast/slow simple moving averages: 9/21 closes, with the previous 21-bar average defining slow-trend slope.
- ATR: arithmetic mean of 14 true ranges, using bid high/low and preceding bid close. This is explicitly a simple mean, not Wilder smoothing.
- Breakout: current bid close strictly exceeds the preceding 3 bid highs for BUY, or falls below the preceding 3 bid lows for SELL. The current candle's high/low is excluded from the breakout threshold.
- Warm-up: max(slow+1, ATR+1, breakout+1), initially 22 completed, available, contiguous bars. Session breaks, missing bars or temporarily unavailable older bars reset eligibility until a contiguous window exists.
- Relative ATR bounds: 0.00005 through 0.005 of current bid close. Zero ATR fails.
- Closing spread: at most 0.2 ATR, calculated from the paired historical closing quotes. This is not an intrabar spread estimate.
- Data age: latest candle close at most one configured timeframe behind the decision clock. This research tolerance does not establish live quote freshness.
- Sessions and explicit closures come from the imported source manifest. Decisions outside open sessions are skipped by replay; direct evaluations reject closed sessions.

All inputs supplied to the evaluator must be complete, available at/before the decision time, strictly ordered by timestamp and source sequence, and match the source timeframe. Future or delayed inputs are rejected rather than silently used. The trailing warm-up window is selected only after those checks.

## Entry and exit definitions

BUY requires fast SMA > slow SMA, slow SMA > previous slow SMA and the strict breakout above prior highs. SELL reverses these conditions. Flat or disagreeing conditions produce no setup, never a forced trade.

A BUY candidate uses the last historical ask close as a proposed entry reference; SELL uses bid close. These are unexecuted reference prices, not fills or evidence that an order could have executed. The future risk/execution path must recheck executable bid/ask, broker contract specifications, minimum stops, price increments, margin and slippage.

Proposed stop distance is 1.5 ATR and target distance is 2 ATR. BUY stop rounds downward and target upward to 10 decimal places; SELL uses the opposite rounding. This preserves explicit storage precision and does not claim broker tick alignment. Nonpositive or inverted protective prices are rejected.

The typed candidate expires one timeframe after decision and declares a maximum holding deadline of 10 bars. Maximum concurrent positions is declared as one. Position sizing, exposure enforcement, timed exits, actual stop/target execution and trade management are **not** implemented by this pure strategy. Their enforcement belongs to the independent risk/execution and backtesting phases. Stored candidates retain the versioned configuration and decision time needed to reconstruct the declared deadlines.

## Mandatory authority boundaries

Every technical decision/candidate carries execution_eligible=false and restrictions for unavailable risk engine, news clearance, unvalidated model, execution lock, unverified exposure and executable quote. No boolean input can turn the research strategy into a broker-authorized order path.

News eligibility is mandatory before any eventual order: initial 30-minute pre-news / 15-minute post-news restrictions and abnormal-condition extensions remain planned for the news component. This phase does not invent a cleared calendar or count news-blocked opportunities as executable trades. The model is neither trained nor activated. No automatic strategy/model approval or mode change occurs.

The setup is invalidated by failed eligibility, an expired candidate, changed quotes/configuration, missing news/risk/account state, or a future risk rejection. Martingale, grids and loss-recovery sizing do not exist in this strategy.

## Local commands

Register the tested implementation/configuration as DRAFT, without activation:

```sh
.venv/bin/python scripts/research_strategy.py --register-only
```

After importing an accepted paired-candle dataset with defensible availability times:

```sh
.venv/bin/python scripts/research_strategy.py --config /absolute/path/to/config.json --dataset DATASET_ID --start 'YYYY-MM-DDTHH:MM:SS+00:00' --end 'YYYY-MM-DDTHH:MM:SS+00:00' --max-decisions 5000
```

Replace placeholders with actual values; no current development dataset ID exists. Decision bounds are inclusive and must lie within the dataset interval. Only open-session candle-close grid times are evaluated. The decision cap is 1–10,000, default 5,000; exceeding it blocks the run rather than truncating results. Research commands return exit 2 for an explicit blocking condition and exit 1 for configuration/storage failures. Only a successful technical replay returns exit 0; that does not claim a financial backtest.

The runner loads an integrity-checked historical window through the gated reader and introduces each candle only after both close and availability time. Delayed earlier-sequence data cannot appear in an earlier decision. It does not reuse a cursor across changing decision cutoffs.

## Reproducibility and persistence

Registration records hypothesis, DRAFT status, exact parameters, configuration hash and an implementation fingerprint over the strategy/replay and relevant data-reader code. A version/config collision or changed implementation under an existing code version is refused; review and bump the code version rather than editing registered evidence silently.

Replay identity includes dataset identity, implementation fingerprint, configuration and exact decision window. Repeated identical runs return the same persisted replay. Each evaluation records time, outcome, reasons, indicator strings, input sequences and any unexecuted research signal. Signals explicitly carry BACKTEST origin and input availability. Each signal gets a point-in-time data reference; the whole-file availability timestamp is not misused as the input window's availability time.

Migration 0004_strategy adds strategy_replays, strategy_evaluations and signal provenance constraints. Replay registration, decisions, candidates, data references and audits commit atomically. Failure rolls back the entire run. No risk assessment, order, execution report, account performance metric or completed financial backtest is created.

## Transaction costs and historical evaluation status

The observed closing bid/ask spread filters candidates. There is no simulated entry/exit fill, commission, slippage, execution delay, position sizing, margin, stop/target ordering or news-aware account path yet. No cost is silently set to zero.

Reports are labelled TECHNICAL_REPLAY_ONLY with financial_backtest_status=BLOCKED_RISK_NEWS_AND_EXECUTION_VALIDATION. Win rate, net expectancy, profit factor and drawdown stay null. Candidate counts and decision counts are not trade counts, winning trades, economic expectancy or out-of-sample validation. Synthetic test outcomes are not baseline performance.

Real historical backtests remain blocked: no genuine dataset is loaded, and independent risk/news/execution-cost components remain unfinished. The later reproducible backtesting phase must compare this baseline after realistic costs and chronological train/validation/untouched-test/walk-forward separation. The 70–80% win-rate objective remains unsupported.
