# Historical market data — Phase 3

The local CSV adapter, structural validator, immutable artifact archive, transactional importer and point-in-time PostgreSQL reader are implemented. An authenticated read-only Windows MT5 export has now supplied raw historical candles; see the current intake status below. No historical dataset has yet been accepted or imported into the development database. No external historical download provider is connected. Tests use clearly marked synthetic TEST_ONLY fixtures in the isolated test database.

## Import workflow

Use only an export you are entitled to store and use for research. Forex Factory calendar ingestion is separate and is not implemented here. The `rights_confirmed` manifest field records your attestation; it does not independently verify a license or the data vendor's accuracy. Do not put credentials, account passwords or signed/download-token URLs in source references.

Prepare a CSV and a completed JSON manifest using `configs/development/historical_manifest.example.json` as a field reference. That example intentionally fails validation until its placeholders, rights attestation and actual trading sessions are supplied. Its currencies/timeframe are examples, not verified broker availability. Preserve the source's exact symbol, including suffixes.

Validate without database access, archival writes or persisted changes:

```sh
.venv/bin/python scripts/import_market_data.py --csv /absolute/path/to/export.csv --manifest /absolute/path/to/manifest.json --validate-only
```

When ready to persist the import:

```sh
.venv/bin/python scripts/database.py
.venv/bin/alembic upgrade head
.venv/bin/python scripts/import_market_data.py --csv /absolute/path/to/export.csv --manifest /absolute/path/to/manifest.json
```

Exit codes: 0 = structural validation accepted; 2 = validation rejected/quarantined; 1 = input contract, storage or database operation failed. Success never means live eligibility, profitability or broker verification. On a failed database operation, no successful import is claimed.

Open the market monitor and refresh. Dataset rows show source, type/basis, time range, parsed-row count, validation status and reason codes. For a populated collection, select a dataset and use Inspect validation to read bounded diagnostics and current source-artifact integrity. Failed imports without a parseable manifest or oversized files cannot be persisted as normal dataset records; the CLI reports failure. A valid manifest with invalid CSV content is quarantined with a report.

## Manifest semantics

- `schema_version`: 1. Unknown keys are rejected; duplicate JSON keys are rejected.
- `source` and `source_reference`: source identifier and non-secret export/license reference. `usage_rights` and `rights_confirmed: true` are required for actual validation/import.
- `symbol`, `base_currency`, `quote_currency`: explicit source identity. Initial supported fiat codes are USD, EUR, GBP, JPY, AUD, CAD, CHF, NZD, NOK, SEK, DKK, SGD, HKD, ZAR, MXN, TRY, PLN, CZK, HUF, CNH and CNY. Equal currencies and metals/crypto are rejected. No account's tradability or contract specifications are inferred.
- `kind`: CANDLES or TICKS. Candle timeframes are M1, M5, M15, M30 and H1. Ticks require `timeframe: null`.
- `price_basis`: BID, ASK, MID or BID_ASK. Ticks require BID_ASK. Single-sided and midpoint candles remain research-only; no missing spread or executable side is invented.
- `source_timezone`: source's original IANA timezone, for provenance. All timestamps in the exported CSV and manifest must already use ISO-8601 UTC with `Z` or `+00:00`. Naive, numeric-epoch and non-UTC exports are rejected. There is no implicit timezone conversion or DST guess.
- `period_start`, `period_end`: explicit UTC interval, end exclusive. Candle intervals align to the declared start and must end within the interval. Both endpoints must align to a whole number of candles. Maximum interval is 366 days.
- `retrieved_at`: actual source export/retrieval time, not a backdated claim. It cannot be in the future and must cover the historical interval.
- `availability_basis`: SOURCE_REPORTED only when the source provides defensible per-observation availability times. With CONSERVATIVE_EXPORT_TIME every row's `available_at` must equal retrieval time. This intentionally prevents pretending an export was available earlier. It can make historical strategy replay unavailable until export time; do not fabricate earlier availability to obtain attractive results.
- `session_timezone` and `sessions`: explicit IANA session timezone and weekly windows. Each window has weekday 0–6 (Monday–Sunday), start_minute 0–1439 and end_minute 1–1440, end exclusive. Split overnight windows across days; overlapping windows are rejected. There is no default broker schedule. IANA timezone rules handle DST.
- `scheduled_closures`: explicit UTC start/end intervals with a reason, e.g. a known source holiday/session closure. Overlaps are rejected. A candle touching a closure or closed session is not accepted as a complete trading-session candle. No weekend/holiday is silently inferred.
- `policy`: versioned research-quality thresholds: default relative price jump 0.05, relative spread 0.01, maximum tick silence 60 seconds. These are conservative test parameters, not broker rules or trading risk settings. A legitimate shock may exceed a threshold: retain and review the quarantined artifact, then submit an explicitly revised manifest if justified. Do not remove losing observations or tune against final test outcomes.

## CSV contracts

Headers must match exactly, with no duplicate, missing or extra columns. UTF-8 and UTF-8 BOM are accepted. Values must be present; decimal prices must be positive, finite and representable as NUMERIC(24,10). No float rounding, row sorting, deduplication, interpolation or forward filling occurs.

Paired bid/ask candles:

```text
opened_at,available_at,completed,bid_open,bid_high,bid_low,bid_close,ask_open,ask_high,ask_low,ask_close
```

BID, ASK or MID candles (the manifest identifies the single basis):

```text
opened_at,available_at,completed,open,high,low,close
```

`completed` must literally be `true` or `false`. Close time is computed from opened_at and the declared timeframe. Incomplete candles are recognized and rejected from accepted historical datasets. Completed candles cannot be available before their close. OHLC relationships and corresponding bid/ask ordering are validated. Candle open/close spread checks do not reconstruct intrabar spread or the unknown intrabar execution path; finer ticks are required to resolve those questions.

Ticks:

```text
observed_at,available_at,bid,ask
```

Ask must not be below bid; availability must not precede observation. Duplicate timestamps are conservatively rejected, including distinct ticks that share insufficient timestamp resolution. Obtain a higher-resolution export rather than silently dropping them.

No example price rows are included because no actual source dataset has been verified.

## Checks and quarantine

The validator checks UTC/time ordering, duplicates, declared period boundaries, completion/availability, price precision and OHLC coherence, spread/price outliers (including OHLC wicks), unexpected candle gaps and tick silence, and session/closure consistency. Missing first and final candles count as missing coverage. Explicit closed intervals are counted separately and are never filled with artificial prices.

Tick spacing is irregular: the gap/boundary checks detect silence beyond the configured policy but do not prove that every vendor tick exists. Boundary handling is conservative; trim the declared interval to defensible coverage rather than treating long boundary silence as complete data. Unknown provider failures reject the dataset.

Limits: 25 MiB CSV, 100,000 parsed rows, 128 KiB manifest, 600,000 potential candle intervals. Diagnostics retain the first 100 issues with an exact total error count and truncation flag. After a row parse failure, row_count means the successfully parsed prefix; the entire import is still rejected. Missing-row counts and reports never constitute performance metrics.

## Persistence and recovery

Migration `0003_market_data` adds historical_datasets, historical_candles and historical_ticks, and explicitly supports the BID_ASK reference basis. New imports require that schema revision.

The importer archives exact CSV bytes and canonical JSON metadata under content hashes in `.local/market-data/`. Import identity combines CSV hash, manifest hash and validator version. Existing artifacts are never overwritten silently. The archive is private local state excluded from Git. Back it up alongside PostgreSQL; source rights may restrict copies or sharing.

Accepted imports atomically persist dataset/report, prices, source reference, event and audit record. Rejected imports atomically persist dataset/report, event and audit, without usable prices or a market-data reference. Identical retries and concurrent identical requests return one dataset identity and one import audit event. Changed data, metadata/policy or validator version produce a distinct identity; corrections do not silently overwrite history.

Files are archived before database commit. A database failure can leave an unreferenced content-addressed file; this is safe and retries reuse it. There is no automatic archive garbage collector. Do not delete archived artifacts as disk cleanup while datasets reference them. On archive loss/corruption or metadata identity mismatch, historical reads are blocked until the exact artifacts are restored. Do not blindly retry a failed order: this module never places orders.

Do not downgrade a database containing real research/trading evidence. A downgrade that encounters retained BID_ASK references may be refused by the previous schema's check constraint; PostgreSQL rolls back the migration rather than converting them to another price basis. Migration rollback tests use only the isolated test database.

## Point-in-time interface

`PostgresHistoricalReader.read(dataset_id, decision_at=..., after_sequence=0, limit=100)` returns accepted, integrity-checked observations only. Candle queries require both close and availability time at/before decision time; tick queries require observation and availability time at/before decision time. Quarantined files are refused. Results carry source sequence IDs and remain historical-only.

Read-only API routes:

```text
GET /api/market-data/datasets/{id}/report
GET /api/market-data/datasets/{id}/observations?decision_at=<aware-ISO-timestamp>&limit=100&after_sequence=0
```

Observation limit is 1–1000. Reuse a sequence cursor only within the same dataset and fixed decision cutoff; if the decision time changes, restart the query so delayed earlier-sequence observations are not skipped. An exactly full final page can yield a cursor followed by an empty terminal page. Missing datasets return 404, quarantine/artifact problems 409, bad queries 422, and database/schema failures 503. No HTTP import endpoint or live quote endpoint exists.

`quote_restrictions` separately checks missing, future/unavailable and stale quotes at an aware decision time. Accepted historical data never becomes a current live feed. Future strategy/backtest services must use the gated reader, preserve input availability and enforce separate mandatory news/risk rules.

## What is still unverified

The demo MT5 connection and raw export authentication have been checked. Independent source license/accuracy, historical broker contract specifications and accepted research-data status remain unverified. There are no baseline performance results. Same-candle stop/target ordering, slippage, commissions, executable volume, margin and economic-news coverage require later strategy/risk/backtesting/integration work. Paired candle fields cannot establish exact tick paths or guaranteed fill prices.


## Current broker-history intake — 10 November 2026

The private authenticated archive has SHA-256
`a465673d34868cb595d9a2b9c1bb2ef546e28e83c429a64ac994283c1de1a274`.
It contains EURUSDm and GBPUSDm, 2,031 completed M15 bars each. The returned
bar-open interval is 11 October 2026 21:00 UTC through 10 November 2026 01:30 UTC.
Four discontinuities per symbol occur across weekends; these observations do not
independently establish the broker's session schedule or completeness.
The original ZIP and its review are retained privately under `.local/research/broker-exports/`.

This archive passes origin authentication, checksums and structural review only.
The owner attested on 10 November 2026 that private research is permitted for this export; the separate private attestation preserves that statement without modifying the signed archive. Independent license verification and redistribution rights are not claimed. Price basis is
unverified, and bar spread cannot reconstruct historical paired bid/ask OHLC or
intrabar order. Do not manufacture an ask side from a bar's spread. No accepted
manifest or database import has been created, and no performance result exists.

The current simulation kernel explicitly requires paired BID_ASK candles
(`services/backtesting/simulation.py`). The export also conservatively timestamps
availability at retrieval; it cannot be replayed as if received at each historical
bar close. Earlier availability must not be invented to bypass that restriction.
Historical contract/cost evidence, calendar evidence and the remaining central-risk
requirements in BACKTESTING.md are still required independently.

### Next source acquisition

Exness documents a Tick History download in Personal Area → question-mark menu →
Tools & Services → Tick History. Download EURUSD and GBPUSD for October 2026,
preserving the exact selected account category, symbol and original ZIP. Retain
any source terms and download time. Start with October because it is a completed
month and does not require assembling the current month day by day. Do not label
these files EURUSDm/GBPUSDm unless the source actually uses those identities.

Official documentation says these downloads contain timestamp, bid and ask fields,
but originate from designated MT4 live servers according to account category;
the user cannot select a specific server. They are a separate historical source,
not proof of matching the Exness-MT5Trial10 demo feed. Inspect the actual file's
format, timestamp semantics, duplicate resolution, completeness, rights and
availability evidence before any adapter or paired-bar aggregation. Preserve
both sides and exact source bytes. No automated download, login, source conversion
or approval has been performed.

Sources checked 10 November 2026:
- https://get.exness.help/hc/en-us/articles/360021547851-Tick-history
- https://www.mql5.com/en/docs/python_metatrader5/mt5copyratesrange_py

### Lossless Exness tick staging

`scripts/stage_exness_ticks.py` streams the original monthly ZIP into a private
SQLite staging file. Specify `--zip`, a new `--output`, exact `--symbol`, `--year`
and `--month`. This is separate from the accepted dataset importer and does not
write the application database. Existing output is never overwritten.

The source hash, exact five CSV field values and source sequence are retained.
Duplicate timestamps remain separate rows; source order is preserved, without
inventing sub-millisecond timestamps. Decimal text is never rounded. Prices with
more than ten decimal places are counted, not silently converted into NUMERIC(24,10).
Timestamps must explicitly end in Z and belong to the declared month. Source/symbol,
header, positive ordered bid/ask prices and nondecreasing times are checked. A malformed
row rejects the whole staging operation. No ZIP paths are extracted. Bounds are
100 MB compressed, 200 MB uncompressed, one exactly named CSV and three million rows.

An integrity-checked temporary database is published exclusively after full parsing
and source hash recheck. Failures remove the temporary file. Staging records carry
`RAW_STAGED_REVIEW_REQUIRED`, unknown rights/availability/session status and false
research-import, backtest and execution eligibility. Gap counts above 60 seconds
are diagnostics, not inferred market closures or missing-feed determinations.
The original archive remains the authority for exact source bytes (CSV quoting and
line endings are not reproduced by the parsed staging table).

For the supplied October 2026 files, EURUSD has 1,039,321 ticks and GBPUSD has
1,280,116. The authenticated demo candle export's private-research attestation
is not automatically applied to this separate download source. Explicit session,
availability, precision and duplicate policies plus applicable rights must be
reviewed before any conversion into accepted data. No paired candles or performance
results are produced by this stage.

### Read-only staged tick diagnostics

`services.market_data.tick_review.review(path)` opens staging SQLite in read-only
mode, checks integrity and contiguous source sequence, rechecks UTC/month, price
ordering and row count, then hashes the staging bytes before and after its scan.
It reports equal-timestamp groups, adjacent repeated versus changed prices, decimal
precision distribution, daily first/last observations and the twenty longest gaps.
Output size is bounded; up to three million rows are streamed without loading the
month into memory. Reports do not repair or approve the data.

Equal timestamp rows with different prices establish an ambiguity at the source's
published timestamp resolution. CSV sequence is retained as provenance, not proof
of intra-timestamp chronology. Any later aggregation must explicitly account for
ambiguous opening/closing ticks rather than silently choose an execution path.
Decimal tails alone are not proof that rounding is permitted. The current live
MT5 symbol digits do not certify this separate historical source's precision.
Observed daily coverage is not a broker session or holiday calendar. The staging
hash detects changes during this review, not a maliciously rewritten prior archive.
Original ZIP hashes and separate source provenance remain necessary.

### Unverified paired M15 research summaries

Run `scripts/build_research_candles.py --staging PRIVATE_SQLITE --output NEW_JSON`
to generate a separate research artifact. Source ticks are checked by the read-only
review first, the staging hash is rechecked after aggregation, and the total tick
count must match. No accepted dataset or application database record is created.
Outputs are private, exclusively published and never overwrite an existing artifact.

Intervals are UTC half-open M15 buckets. Each observed tick contributes once;
empty intervals are omitted without filling. Exact Decimal prices are retained,
including precision beyond the accepted dataset contract. Bid and ask high/low
are independent extrema of actual supplied observations; their occurrence times
need not coincide and no intrabar execution path is inferred.

Opening/closing prices are reported only when the first/last observed timestamp
group has one paired numeric price. If that group contains conflicting prices,
both sides at that edge are null and explicitly flagged. Source row order is not
used to resolve market chronology. An interior conflicting group does not make a
later unique closing timestamp ambiguous, but cannot support tick-order execution.
Each summary retains its source sequence range, count, first/last observed tick
and largest observed silence including boundary silence.

A closed time bucket is not proof of complete broker coverage. The artifact keeps
coverage/session/availability unverified and availability timestamps null. It is
not the accepted candle CSV contract and cannot be fed directly into the backtester.
There is no silent decimal rounding, data-rights attestation, session reconstruction,
backdated availability or live/demo source equivalence. Research import, backtest
and execution eligibility all remain false.

### October coverage and economics evidence checkpoint

All 2,319,437 source ticks are accounted for by the paired summaries. Both symbols
show four weekend-spanning empty ranges. In addition, EURUSD has no supplied ticks
in [2026-10-08 21:00, 21:15) UTC, while GBPUSD contains that bucket. This is an
observed source difference, not proof of a feed failure or scheduled closure.
It remains empty; no candle is copied from GBPUSD, the demo terminal or an adjacent
interval. There are 167 EURUSD and 124 GBPUSD observed buckets with silence over
60 seconds (including boundary silence). Session and completeness review is pending.
Private per-symbol coverage records retain the exact source hashes and interval list.

An incomplete private evidence record (`october-2026.evidence-needed.json`) records
unknown historical contract, cost, sessions, rights and availability fields as null.
It is deliberately not the valid economics JSON consumed by the backtest CLI.
No zero commission, default tick value, swap exemption or slippage estimate has
been inferred from the candles. Observed bid/ask spread is a quote property and
cannot establish realized fill costs or replace fees and slippage evidence.

The Exness commission guidance checked 10 November says Standard, Standard Cent
and Pro are commission-free, unlike Raw Spread and Zero. That general guidance
does not bind the historical downloaded feed to an exact account category, nor
prove other fees, rollover, conversion or October contract specifications. The
instrument-hours page supports instrument/date/timezone schedule selection;
its generic rollover discussion is not sufficient to classify the EURUSD gap.
The next evidence collection is dated October instrument schedules and contract
specifications with account category/currency. Current screenshots must retain
capture date and remain current-reference evidence unless their historical
applicability is established. Rollover-dependent experiments exceed the current
constant-economics backtest model without further implementation.

References checked 10 November 2026:
- https://get.exness.help/hc/en-us/articles/4405235684498-Instrument-trading-hours
- https://get.exness.help/hc/en-us/articles/360012007919-Are-trading-accounts-charged-a-commission-fee

### Current screenshot references received 10 November 2026

Two owner-supplied screenshots are retained privately with image hashes and a
manual transcription under `current-reference/`. The selected page tab is Standard.
EURUSDm shows average spread 0.8 pips and commission $0 per lot/side; GBPUSDm shows
1 pip and $0 per lot/side. These averages are not used as October spreads, and the
page selection is not independently authenticated proof of the actual account or
historical tick download category. Historical economics fields remain null.

A public documentation search on 10 November did not establish an authoritative
October-specific specification archive. The Forex help page, when opened, stated
an update on 9 November; search-result dates alone are not a historical snapshot.
Historical applicability requires dated broker evidence or explicit broker
confirmation. Request October contract size, tick size/value and currency basis,
commission/fees, swap terms and instrument sessions/closures, including the EURUSD
8 October 21:00–21:15 UTC gap. No support message has been sent by the agent.

### Strategy-compatible research timeframes

The research summary CLI now accepts `--minutes 1`, `5` or `15` (default 15).
All intervals are built directly from original staged ticks, rather than splitting
or interpolating coarser bars. The baseline strategy supports M1/M5, so M15 summaries
are not relabeled or passed into it. Aggregation remains bounded to one staged month,
three million ticks and 45,000 observed buckets. Exact decimals, ambiguous-edge nulls,
empty intervals, source counts/hashes and all unverified eligibility flags are preserved.
Changing timeframe does not resolve rights, historical cost, session, availability,
calendar or model-evidence requirements. No strategy run or profit calculation is
performed by this command.

### November 15–20 holdout archives

The public checklist is `configs/research/november-15-20-2026-holdout-archives.json`.
Inspect a local folder of daily Exness ZIP files without staging or import:

```sh
.venv/bin/python scripts/holdout_archives.py --folder /absolute/path/to/zips
```

Exit 2 means files are missing, hashes disagree, or the operator skipped the archives.
`OPERATOR_SKIPPED` means those ZIPs will not be collected; it is not a completed holdout,
licensed rights, research import eligibility or empirical acceptance. `COMPLETE_FILES`
means the named ZIPs are present and match the frozen identities; that still does not
prove session coverage. Default folder `.local/research/exness-ticks` is private and is
not part of the repository.

On 7 December 2026 the operator skipped the November 15–20 daily archives. That week is
excluded from completeness checks and is not an accepted out-of-sample result.
