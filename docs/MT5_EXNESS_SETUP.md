# Phase 9: Windows MT5 bridge — initial read-only foundation

## Recorded states

- **Initial implementation (Phase 9 text below):** software foundation only. No terminal, Exness account, or Mac-to-VM transport was connected in that increment.
- **Later verified state:** a Windows Tailscale sender and Mac receiver have delivered authenticated demo telemetry. That is observation, not dispatch, reconciliation approval, or live unlock.
- **Current operational state (16 December 2026):** the receiver and inspectors exist. Telemetry is **not** treated as current unless a journal receipt is inside the 45-second window. Last Windows posts in this environment were stale (November 2026). Restart the sender on Windows to refresh observations. Reconciliation remains UNVERIFIED. Trading remains locked.

Implemented: a Windows-side read-only adapter, portable demo-observation schema, signed observation envelopes and a persistent replay journal. No Windows terminal, Exness account or Mac-to-VM transport is connected or verified. No order-submission method or executable order message exists in this increment. Trading remains locked.

## Platform and package boundary

MetaTrader5 is imported lazily only after the loader verifies Windows and the `win-amd64` Python ABI. The macOS application does not import the optional MT5 package. Portable unit tests inject explicitly synthetic TEST_ONLY terminal responses; they do not run MT5.

As checked 7 November 2026, [MetaTrader5 5.0.6231 on PyPI](https://pypi.org/project/metatrader5/5.0.6231/#files) provides a CPython 3.13 Windows x86-64 wheel. The separate Windows requirements pin that package and Pydantic. They are not a complete transitive Windows lock. Actual resolution, terminal IPC and x64-emulation compatibility on Windows ARM must be tested on the real VM. A wheel listing is not certification of Apple Silicon/Windows VM compatibility.

Before installation, establish VM capacity/licensing and record Windows/VM version, Python ABI, terminal build and package versions. No VM software was installed or purchased by this increment. If x64 Python plus the official package cannot communicate with the terminal on the intended VM, report the compatibility blocker and evaluate a supported Windows x64 host; do not silently substitute Wine or an unofficial broker API.

## Read-only demo probe

Inside an already provisioned Windows environment, copy the repository and create a dedicated x64 Python 3.13 environment. Verify `python -c "import sysconfig; print(sysconfig.get_platform())"` reports `win-amd64`, then install `windows/mt5_execution_bridge/requirements.txt` there. Do not install those dependencies into the Mac application environment.

Use a trusted broker-supplied MT5 terminal and sign into the intended Exness demo account inside Windows. Credentials remain in Windows/terminal storage and must not be pasted into chat or checked into source. Obtain exact account/server/company identity from the actual terminal and account setup; no server names or undocumented Exness endpoints are invented here.

Create a private local profile JSON containing:

- `terminal_path`: the explicit local terminal64.exe or terminal.exe path;
- `expected_login`: positive demo account ID;
- `expected_server`, `expected_company`: exact expected terminal account fields;
- `symbols`: 1–20 exact broker symbols, including any broker suffix;
- optional `timeout_ms` (default 5000) and `max_quote_age_seconds` (default 2).

Symbols must already be selected in Market Watch. The probe does not change symbol selection or terminal trading settings. Profiles contain no password field. Use a private location outside source control, for example under `.local`.

```powershell
python windows/mt5_execution_bridge/probe.py --profile PRIVATE_PROFILE_JSON --output NEW_PRIVATE_OBSERVATION_JSON
```

This explicit command initializes the configured terminal, which may start/use its saved terminal session, reads account identity before and after collection, reads symbol specifications and broker-timestamped bid/ask, reads positions and checks terminal connectivity. See [MetaQuotes initialize](https://www.mql5.com/en/docs/python_metatrader5/mt5initialize_py), [account_info](https://www.mql5.com/en/docs/python_metatrader5/mt5accountinfo_py), [symbol_info](https://www.mql5.com/en/docs/python_metatrader5/mt5symbolinfo_py), [symbol_info_tick](https://www.mql5.com/en/docs/python_metatrader5/mt5symbolinfotick_py), and [positions_get](https://www.mql5.com/en/docs/python_metatrader5/mt5positionsget_py).

The account must match all configured identity fields and the SDK's DEMO trade-mode constant. Account switching during the probe, real/contest modes, unavailable fields, None position results, stale/crossed/future quotes and disconnected terminals refuse a successful observation. Zero positions is accepted only from an actual empty terminal result, never inferred from None. Shutdown runs on success or failure. Console output is a receipt/error class rather than raw account data or credentials. The private output must not already exist. Store it with appropriate NTFS ACLs; Python file mode alone is not a Windows access-control guarantee.

Amounts are converted from terminal numeric values through decimal strings and validated against the application's numeric limits. This preserves the terminal's exposed values, not precision absent from the SDK. Unsupported/nonfinite values fail. Symbol stop/freeze levels remain explicitly in points; no pip/tick equivalence is assumed. Tick-loss currency interpretation, conversion, margin bounds, cashflow baselines, fees and reconciliation proof are not established by this probe. Missing broker properties are not invented.

The report remains execution-ineligible and reconciliation_status UNVERIFIED. Positions are observations, not proof that all orders/deals or lost submissions have been reconciled. No login credential operation, order request, modification or position close is implemented.

## Observation authentication and replay protection

`services.mt5_bridge.protocol` defines only version-1 DEMO_OBSERVATION messages. Each has a UUID, configured bridge ID, UTC send/expiry times, typed demo payload and HMAC-SHA256 signature. A dedicated 32–128 byte secret must be provisioned privately at both ends; no operational secret was generated or embedded. Canonical serialization includes identity, timing and the full payload. Verification uses constant-time signature comparison, expected demo login/server/company binding, strict message/quote freshness and a 1 MiB input limit.

Messages live at most ten seconds and their capture must be within two seconds of send. Receiver quote freshness is independently bounded to two seconds. Clock synchronization is required; future messages are rejected. Authenticated accepted message IDs are committed to a local SQLite journal before returning a verified observation. Duplicate IDs remain rejected across fresh database connections/process restarts. Journal failure blocks acceptance. There is no automatic history purge; the initial 100,000-message capacity requires reviewed retention/rotation planning before continuous collection.

HMAC provides integrity/authentication, not encryption or independent proof that the sender ran a genuine SDK. No listener or public endpoint was opened. A future transport must use a restricted host-only/private network and a reviewed confidential channel where required. Order messages and LIVE modes are rejected by this observation schema. An observation signature is never a risk approval or proof of a broker fill.

## Sprint 13 observation preflight (read-only)

On macOS, inspect journals and Tailscale without starting a sender:

```text
.venv/bin/python scripts/observation_preflight.py
.venv/bin/python scripts/observation_session.py
```

On Windows, after copying the private profile and pairing, run the sender preflight. It does not call `send.py` and does not print secrets:

```text
python -m windows.mt5_execution_bridge.preflight --profile PRIVATE_PROFILE_JSON --pairing PRIVATE_PAIRING_JSON
```

This sprint does not authorize starting the sender from a remote session. After you start it locally on Windows, `GET /api/research/observation-session` reports actual receipt counts and timestamps. Telemetry freshness (15s) and inventory freshness (45s) stay independent. Stale journals remain `DISCONNECTED` / `STALE`. Preflight success is not a current observation.

## Remaining Phase 9 requirements

Windows/Exness demo identity, authenticated private transport, Mac observation ingestion and basic source freshness/health have since been verified. Complete position/order/deal reconciliation, approved-command authorization, persistent execution lifecycle/idempotency, broker order validation and demo order responses remain unfinished. Ambiguous execution outcomes must eventually reconcile against actual broker state before retry; this initial read-only protocol does not claim to implement execution recovery. No live trading or automatic demo-to-live promotion is available.

## Private dashboard telemetry

The dedicated receiver runs separately from the local main API. Bind it only to
this Mac's Tailscale IPv4 address on port 8787. It accepts `/telemetry` POSTs only
from the configured Windows Tailscale address. The main API remains loopback-only.
Tailscale supplies network encryption; a dedicated HMAC secret additionally
 authenticates messages. No public port forwarding is required.

Create a private pairing JSON matching `services.mt5_bridge.transport.Pairing`:
`endpoint`, `bridge_id`, `secret` (32–128 bytes), `expected_login`,
`expected_server`, and `expected_company`. Do not commit, print, or share this
file publicly. Transfer it only to the intended Windows device. Stop the receiver
and replace the pairing secret if the pairing file is exposed.

Mac receiver:

```text
.venv/bin/python -m services.mt5_bridge.receiver --pairing .local/bridge/pairing.json --journal .local/bridge/telemetry.sqlite --peer WINDOWS_TAILSCALE_IP
```

Windows sender, with the existing private demo profile:

```text
.venv\Scripts\python.exe -m windows.mt5_execution_bridge.send --profile demo-profile.json --pairing bridge-pairing.json
```

The sender samples every five seconds after each attempt and uses no system HTTP
proxy or redirects. Ctrl+C stops it. It sends an authenticated stale/unavailable
heartbeat when no usable observation exists, without including account metrics.
Only observations received with quotes no older than two seconds expose the
symbol list and position count. Dashboard freshness expires independently of the
sender, and updates older than 15 seconds show disconnected. A heartbeat does not
prove current broker connectivity or establish reconciliation.

Reports expire within ten seconds. Signature, account identity (when an observation
is included), timestamps, replay and ordering checks fail closed. Accepted report
and replay ID updates commit atomically in a private SQLite journal. At 100,000
reports the receiver refuses more until operator maintenance; do not erase the
journal while reusing the same secret. Rotate the secret and archive the journal
for a new session. At five-second intervals maintenance is needed within about
six days. No order endpoint or execution eligibility is introduced.

`GET /api/bridge/status` exposes only telemetry health, timestamps, fresh symbol
names and position count; it does not expose secrets, login numbers or balances.
The existing account metrics remain unavailable until their independent audited
integration is implemented. This telemetry is not an input to order authorization.

### Diagnosing intermittent observations

The v4 sender adds fixed diagnostic codes to its console output, without printing
raw exceptions, account values, passwords or pairing keys. `BROKER_QUOTE_TOO_OLD`
means the existing freshness limit was exceeded. `FUTURE_QUOTE_TIMESTAMP` means
broker timestamps are ahead of the Windows observation clock; clock synchronization
needs checking, rather than permitting future observations. `COLLECTION_TOO_SLOW`,
`TERMINAL_DISCONNECTED`, and `DEMO_IDENTITY_UNAVAILABLE` identify separate read
failures. `TERMINAL_DATA_INVALID` may include a schema field name, never its value.
HTTP rejection is distinguished from connection failure. Freshness limits and
execution eligibility are unchanged. Five-second sampling and a two-second quote
limit can produce stale intervals even with a working connection; do not label
these intervals fresh or infer a broker outage solely from stale quotes.

Stop the sender with Ctrl+C before extracting a code update, then restart it.
The v4 diagnostics ZIP contains only the three updated Python source files,
with no pairing key or profile. Use the resulting reason codes to establish the
Windows-side cause before changing session lifecycle or polling intervals.

### Broker quote decimal precision (v5)

Windows evidence identified intermittent `decimal_max_places` validation failures
on the broker bid. The SDK supplies binary doubles, which can carry representation
noise beyond the instrument's declared digits. The reader now checks that MT5
`digits` is an integer in 0–10 and `point` equals 10^-digits. It normalizes bid/ask
to that decimal quantum only when the exact double is within two binary ULPs of
the resulting decimal. Larger off-grid differences, unsupported precision,
inconsistent metadata, nonfinite numbers and crossed quotes remain rejected.
This does not expand the schema's decimal precision, change quote timestamps,
round arbitrary prices to a convenient grid, or authorize execution.

### One-second telemetry and current dashboard values (v6)

The sender now targets a one-second start-to-start interval, deducting time spent
collecting/sending. Requests remain serial, with a minimum 50 ms delay after a slow
attempt and five-second start-to-start backoff on delivery failure. This improves
continuity without guaranteeing a tick on every cycle. The same two-second quote
freshness checks remain active on both devices.

The receiver now timestamps replay IDs with report expiry and prunes only IDs
expired for over one hour, inside the same write transaction. Authentication and
short report lifetime are checked before journal access, so pruning cannot make
an expired signed report valid again. Existing legacy IDs with unknown expiry are
preserved during the additive migration. The 100,000-ID capacity guard remains.
This supersedes the earlier six-day journal-maintenance estimate for new reports.

The dashboard API returns a redacted `data` object only while the accepted
observation is fresh: account currency/balance/equity/free margin, exact decimal
bid/ask/spread and quote timestamps, and observed positions. Login, server and
company are not exposed by this endpoint. `valid_until` is the earliest account,
capture or quote timestamp plus two seconds. Stale or disconnected results have
`data: null` and unknown position count. The browser independently hides the data
at that deadline, polling without overlapping requests and rechecking on visibility
changes. Temporary upstream errors clear displayed values rather than retaining
old figures. Zero positions is shown only for a fresh, explicitly empty position
observation; it is not proof of order/deal reconciliation. Daily P&L, drawdown,
risk utilization, order submission and reconciliation approval remain unavailable.

### Bounded order/deal evidence (v7)

Every 30 seconds the sender separately reads all current pending orders and
positions and a rolling 24-hour order/deal history. Calls are serial with quote
collection; no orders are placed or modified. Account identity is checked before
and after collection and must remain the configured demo account. Active orders
and position identity/volume are read twice; historical totals must match returned
rows and remain unchanged. None/error responses, changed counts or current state,
duplicates, future/out-of-window deal times, oversized results and disconnects
produce no evidence report. History is limited to 2,000 orders and 2,000 deals,
with at most 1,000 active orders/positions and a 1 MiB signed report. Results are
not silently truncated. The reads are not an atomic broker snapshot.

Evidence includes broker identifiers and type/state codes without inferring
unsupported semantics; cashflow deals, commissions, swap and fees are preserved
separately. The latest evidence is authenticated and stored separately at
`.local/bridge/inventory.sqlite` through the same private peer restriction and
HMAC pairing. The signed message kind is `DEMO_INVENTORY`, so quote telemetry
cannot be substituted for an inventory packet. Expiry, replay and ordering checks
apply independently. The receiver does not expose trading endpoints.

`GET /api/bridge/inventory` exposes redacted counts and window timestamps only.
After 45 seconds without a new evidence report the counts become unavailable.
A deal referencing an order absent from the evidence is counted for review; that
order may legitimately be older than the 24-hour window. Zero unmatched references
is never reconciliation approval. Full order/position lineage, opening cash and
position baselines, monetary conservation, older history, and unknown command
outcomes remain unresolved. `reconciliation: UNVERIFIED` and
`execution_eligible: false` are enforced regardless of counts. This completes the
bounded-evidence collection step, not full reconciliation or execution recovery.

Official read APIs: [active orders](https://www.mql5.com/en/docs/python_metatrader5/mt5ordersget_py),
[order history](https://www.mql5.com/en/docs/python_metatrader5/mt5historyordersget_py),
[deal history](https://www.mql5.com/en/docs/python_metatrader5/mt5historydealsget_py).

### Immutable observed starting baseline and forward checks

The Mac can pin a local `OBSERVED_FLAT_START` using matching authenticated account
and inventory evidence. Both identities must match the configured demo account;
account/quotes must still meet the two-second limit; inventory and quote captures
must be within two seconds. Both position sets, pending orders and the full
returned 24-hour orders/deals window must be explicitly empty. None, missing,
invalid or stale source data cannot become a baseline. This is a prospective
observed starting point, not a certified broker opening balance or an atomic
broker snapshot.

```text
.venv/bin/python -m services.mt5_bridge.baseline --directory .local/bridge --wait-seconds 60
```

The private `.local/bridge/baseline.json` is created exclusively, never overwritten
or automatically rolled forward. It retains the original signed source packets,
message IDs, hashes, account identity and starting amounts; no pairing secret is
embedded. On reads, signatures, hashes, identities, amounts, timestamps and flat
source state are validated against the baseline. This detects modified evidence;
it does not claim protection against an operator who controls the filesystem and
replaces all evidence with another valid historical source. Interrupted writes
fail closed and require operator recovery rather than automatic reset.

Forward checks compare only fresh authenticated account evidence and inventory
no older than 45 seconds. They flag a 24-hour history window no longer covering
the starting point, new orders/deals/positions, currency changes, or a changed
balance without activity evidence. Matching balance plus no observed activity
is `NO_ACTIVITY_MATCH`, always `reconciliation: UNVERIFIED`, never permission to
trade. Any activity requires further deal/position lineage and cashflow analysis;
no unsupported conservation or P&L calculation is inferred. Baseline data is not
fed into risk approval, order authorization or an execution endpoint.

`GET /api/bridge/baseline` exposes a redacted historical starting balance/currency
and timestamp plus the current comparison state. Account IDs, broker passwords,
source packets and pairing secrets are not exposed. The historical reference is
explicitly labelled separately from current balances; comparison results expire
with their source quote/account deadline. Baseline failures and missing current
evidence cannot silently become a match.

### Supported forward cashflow review

The Mac now performs exact-decimal balance arithmetic for a deliberately limited
subset of post-baseline broker evidence. Flat accounts with no pending orders
must have account and inventory captures within two seconds, full baseline-window
coverage, no ambiguous boundary events, and consistent deal/order/position links.
Supported deals are ordinary buy/sell entries and exits plus plain balance
operations. Credit, correction, canceled-deal replacements, reversals, close-by,
dividend, tax and other unsupported transaction types produce review states, not
invented cashflows. Plain balance operations must have no symbol, order/position
reference, volume, price or extra monetary components.

Trade entries and exits are checked in observed timestamp order. Same-time mixed
entry/exit sequences require review rather than assuming ticket order proves
execution order. Entries/exits must respect direction, symbol and position
identifier; all position quantities must end at zero, matching the observed flat
account. Partial fills are added exactly. Each history order's filled volume must
match initial minus remaining volume, deal direction must match its order type,
and only canceled/filled/expired terminal order states with completion times are
supported. Missing links, over-closes, unfinished quantities and reused closed
position identifiers remain unresolved. This is not a general hedging/netting or
execution-recovery implementation.

For supported evidence only:

```text
expected balance = baseline balance + trade profit + balance operations
                   + commission + swap + fees
comparison difference = observed balance - expected balance
```

Signed broker amounts are used directly; no unverified rounding or tolerance is
introduced. Balance operations are shown separately from trade profit. A zero
difference is `CASHFLOW_MATCH`; a nonzero difference is `BALANCE_MISMATCH`.
No activity retains `NO_ACTIVITY_MATCH` or `UNEXPLAINED_BALANCE_CHANGE`. These
results remain `reconciliation: UNVERIFIED` and execution-ineligible, because
separate broker reads, older history and unknown command outcomes are not full
reconciliation proof. Incomplete reviews return no totals. The dashboard validates
the decimal arithmetic independently and hides the calculation when source
freshness expires. No Windows update or new broker operations are required.

Field definitions follow the official
[MetaQuotes deal properties](https://www.mql5.com/en/docs/constants/tradingconstants/dealproperties).

### Persistent authenticated reconciliation review log

The Mac receiver now records evaluable comparisons in a separate private
`.local/bridge/reviews.sqlite` journal after authenticated telemetry or inventory
arrives. HTTP GET status/history requests remain read-only. No baseline or no
fresh evaluable evidence produces no invented review. Repeated identical state
and cashflow results for the same inventory/baseline are deduplicated; new
inventory checkpoints and changed assessments can create new records.

Each record retains the comparison, original signed account/inventory packets,
and the original baseline archive. It is linked to its predecessor and signed
with the existing private pairing key. A separately signed head binds record
count and final digest. Reads verify the full retained chain and head; body
changes, missing middle records, and tail removal with the retained signed head
fail closed. Insert and head update commit in one SQLite transaction. Concurrent
duplicates create one record; failed writes cannot leave a partial record/head.

This is an authenticated append-only application log, not an externally notarized
ledger. Someone controlling the pairing key can forge signatures; a complete
rollback of the database and its signed head to an older valid snapshot is not
detectable without an external anchor. Key rotation requires an explicit archival
and verification plan; it is not silently treated as a fresh empty log.

Capacity is bounded to 10,000 records and 128 MiB of retained record bodies.
At capacity, further recording refuses and existing evidence is preserved;
archival is required. This does not relax any current source checks or authorize
trading. Review-storage failure is logged separately from successful telemetry
acceptance. The dashboard exposes verification status, latest 20 redacted records,
and archival need; it does not expose broker login, raw evidence or pairing keys.
Historical assessments remain explicitly historical and never count as current
clearance, even when a past balance comparison matched. Failed verification or
unavailable storage clears history display rather than showing a false zero.

### Cross-window history coverage

Comparisons can now reconstruct an internal history view from the authenticated
review log plus the latest 24-hour broker inventory. Every saved packet must
match the current baseline, bridge and account identity; the signed log/head and
individual inventory signature are checked. The internal view preserves validated
order/deal models and uses current pending orders, current positions and current
capture time. Wire schemas and Windows collection limits remain unchanged.

Coverage is proved by the union of overlapping source intervals from baseline to
the latest inventory boundary, not by assuming uninterrupted network uptime.
Nested intervals are allowed. Identical broker tickets are counted once. Changed
order/deal records, a previously reported deal disappearing from a later window
that still covers its timestamp, or late-added activity inside an earlier covered
window require review. Deals legitimately aging out of the newest window remain
in the accumulated cashflow evidence. History gaps, future-ordered snapshots,
wrong accounts, corrupt archives and unsupported horizons fail closed.

The accumulator is bounded to 30 days and 10,000 unique orders/deals and preserves
the original baseline. It does not silently roll forward or reset balances. A
small in-memory cache avoids repeated archive scans when file metadata, current
inventory, baseline and pairing identity are unchanged; file changes invalidate
it. This inherits the log's trusted-filesystem/full-rollback limitations and is
not external notarization. Current-window comparisons are also checked against
saved windows when available, so conflicting older evidence is not ignored.

The dashboard exposes coverage dates and saved-window count, with explicit review
states for gaps and revisions. Calculations still require current authenticated
account data and closely timed current inventory. Continuous historical coverage
is not proof of atomic broker state, older pre-baseline cashflows, all position
semantics or unknown command recovery. Reconciliation remains UNVERIFIED and
execution remains ineligible. No Windows update is required.

The deployed receiver is a single process. In-process review source selection,
archive lookup and append are serialized, including first-log initialization, so
concurrent identical callbacks do not create an artificial archive-error review.
SQLite still provides transactional duplicate rejection for appends. Multi-process
recorders require a separate coordination design and are not enabled here.

## Raw historical candle export (v8)

Stop the Windows sender with Ctrl+C before exporting; keep the configured demo terminal open.
Run `Export-Legibel-History.cmd` from the existing LegibelBridge folder. It requests up to
30 days of completed M15 candles for the exact configured symbols and writes
`research\mt5-history-30d.zip`. Existing exports are never overwritten. Restart the normal
sender after the export finishes.

The SDK supplies UTC bar-open times. The unfinished current bar is excluded. Available
history can be limited by the terminal's loaded history / Max bars setting; an export is
not proof of complete coverage. Gaps are counted and preserved. CSV availability times
conservatively record export time, not a claimed historical publication time. Current
precision metadata and SDK bar spread do not certify historical contracts, costs or
bid/ask basis. Licensing, sessions and research acceptance remain unverified. No fills,
missing bars or executable prices are generated. Trading remains locked.

The ZIP is authenticated with the existing private pairing key; that key is never included.
Transfer the resulting ZIP privately to the Mac, then inspect it without importing data:

```sh
.venv/bin/python scripts/review_broker_export.py --zip /absolute/path/to/mt5-history-30d.zip
```

A successful review checks authentication, hashes, identity, bounds and candle structure.
It grants no data rights, strategy validation, backtest acceptance or trading approval.
SDK reference: https://www.mql5.com/en/docs/python_metatrader5/mt5copyratesrange_py

## Windows PowerShell — observation sender (16 December 2026)

Observation only. Do not arm dispatch. Do not send orders.

1. Start the trusted MT5 terminal and confirm the expected **demo** login, server, and company.
2. Confirm Tailscale: `tailscale status` shows the Mac receiver peer.
3. Activate the existing Windows x64 virtual environment used for this bridge.
4. Confirm the private profile and pairing files still match that demo identity.
5. Start the sender (paths are yours; keep them off Git):

```powershell
python windows\mt5_execution_bridge\send.py --profile PRIVATE_PROFILE.json --pairing PRIVATE_PAIRING.json
```

6. Look for `Delivered: FRESH_OBSERVATION` or an explicit stale/unavailable reason. Failed delivery is not a fresh quote.
7. On the Mac, `GET /api/research/observation-producers` must show inventory last-received time separately from CURRENT. Stale receipts stay stale.
8. Confirm `GET /api/bridge/inventory` is evidence-available only while the 45-second window holds.
9. Stop the sender with Ctrl+C. Do not interpret a stopped sender as a current observation.
