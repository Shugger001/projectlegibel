# Phase 8: calendar provider and initial news policy

Phase 8 has started. Provider contracts, a hash-pinned local snapshot reader, event/revision validation and a pure news restriction policy are implemented. Persistent manual imports and read-only status/restriction APIs are now available. No live calendar feed or genuine calendar snapshot is connected. The calendar-backed risk producer is implemented; application-wide calendar availability remains unavailable because no genuine snapshot or live market producer is configured.

## Source access review

Reviewed on 7 November 2026: [Forex Factory official calendar](https://calendar.forexfactory.com/calendar) and [Forex Factory notices](https://www.forexfactory.com/notices). The notices restrict copying calendar content and require use of the supplied interfaces/instructions. An authorized automated feed suitable for this application has not been established. No scraper, authentication bypass or background web retrieval was implemented.

The provider interface supports a permitted future feed. The current alternative accepts local data whose usage rights have been established separately. Manual entry/import does not itself confer permission to copy Forex Factory data. Source ownership/permission references must be recorded; structural validation and matching hashes do not independently authenticate licensing or factual completeness.

## Snapshot contract

`CalendarSnapshot` declares source, permission reference, explicit rights/source-verification/coverage-completeness attestations, covered currencies, UTC coverage interval, retrieval timestamp, expiration timestamp and bounded event revisions. The manual reader requires an exact file SHA-256 and accepts at most 10 MiB and 10,000 event revisions.

Each event stores ID, revision, title, currency, scheduled UTC time or explicit unknown time, original source time, optional IANA timezone, impact, forecast, previous value, actual value, release status, state verification, released UTC time and when the revision became known. Forecast/previous/actual fields remain separate. No value is imputed. Actual/release time cannot accompany an unreleased event. A released event requires a release timestamp known by the observation. An actual value can remain absent for nonnumeric releases such as speeches.

Duplicate revisions, backwards revision knowledge, future observations, uncovered currencies, invalid timezones and scheduled events outside declared coverage are rejected. At assessment time the highest known revision supersedes older schedules. A snapshot must include all relevant events inside its attested coverage; omitted events cannot be detected from a self-declared empty file alone.

## Initial configurable policy

Default pre-news restriction is 30 minutes, post-news restriction 15 minutes, maximum snapshot age 15 minutes, and restricted impacts HIGH and UNKNOWN. These are initial testing parameters, not universal trading rules or validated strategy settings. UNKNOWN impact cannot silently evade the restriction window. Additional impacts and broader-risk currencies are configurable.

The evaluator receives explicit base/quote currencies, never guesses broker symbol suffixes. Unrelated currencies do not restrict a pair unless configured as broader risks. Coverage must include both currencies and the complete before/after assessment horizon. Missing, stale, expired, future, invalid or unverified snapshots restrict entries. Provider exceptions and malformed returns fail closed with reason codes.

Upcoming relevant restricted-impact events block inside the pre-news window. Verified released events use the actual release timestamp for the post-news window, including delayed releases. A passed but unverified release stays blocked even if its originally scheduled post-window has expired. Unknown times, delayed/unknown release state and unverified released/cancelled state are conservative blocks. Only confirmed cancellations are ignored.

When configured to extend restrictions, abnormal or unknown spread/volatility state returns WAIT_FOR_STABILIZATION. Stable flags are caller-supplied evidence, not facts inferred by this module. A normal clear snapshot produces no news action; it is not trade authorization. AVOID_NEWS and WAIT_FOR_STABILIZATION are available restriction actions. Selecting an independently validated news strategy is not implemented because no such strategy is approved. No live trading rule is invented.

All assessments are execution-ineligible and specify existing_position_action NONE. No order, account, stop, position closure or emergency-stop state is modified.

## Offline assessment command

```sh
.venv/bin/python scripts/check_calendar.py --snapshot PERMITTED_SNAPSHOT_JSON --sha256 EXACT_HASH --base EUR --quote USD --at UTC_TIMESTAMP
```

The command validates and assesses a supplied file; it does not persist/import events, fetch a website or approve a trade. Exit 2 means restricted, exit 1 means command failure. The CLI has no market-stability producer, so outside active news windows it conservatively waits for verified stabilization rather than manufacturing a clear market state.

## Remaining Phase 8 work

Persistent imported snapshots/coverage and revision audits are implemented. Dashboard availability/reason reporting is implemented. The central risk NewsEvidence adapter and provenance/availability binding are implemented. Authorized live-provider retrieval/refresh and empirical provider validation remain unavailable. Authorized Forex Factory access or another permitted source is an external requirement. `GET /api/research/calendar-files` inspects local JSON without fetching a site, importing a dump, or copying event titles. A Forex Factory–shaped array is `UNAUTHORIZED_LAYOUT` and is not a rights-attested snapshot.

## Persistent local imports and read-only status

```sh
.venv/bin/python scripts/import_calendar.py --snapshot PERMITTED_SNAPSHOT_JSON --sha256 EXACT_HASH --source manual_calendar
```

The explicit source argument must match the snapshot source. A successful import means a structurally accepted, rights-attested local snapshot was recorded, not that its external provenance or trading eligibility was independently established. Exit 0 means accepted, exit 2 a recorded rejection, exit 1 no successful import. Files too large to read, invalid command arguments and database failures cannot produce successful receipts.

Accepted bytes are atomically archived under `.local/calendar` by content hash. Each import attempt gets its own immutable `calendar_imports` record and audit/system event. Repeated input attempts are recorded for traceability; identical event revisions are reused rather than duplicated. Rejected snapshots do not publish events. Unconfirmed-rights inputs are not copied into the archive. Artifact-write failures become recorded rejections where database access is available; failed database transactions cannot publish a successful snapshot.

The latest attempted import governs the source. A rejected latest refresh blocks the stored provider; it does not silently fall back to an older accepted snapshot. File hashes, persisted payload, source identity and retrieval metadata are checked when reading. Historical lookups cannot see an import whose local import timestamp is later than the requested decision time. This manual importer does not claim that an archive loaded today was available in a historical trading process.

New imports reject retrieval-time rollback, conflicting contents under an existing event revision, revision rollback, backwards event knowledge and disappearance of unresolved events inside continued coverage. Confirmed released/cancelled events may leave subsequent snapshots. Rescheduling/corrections require new revisions. Explicitly unknown scheduled times remain NULL, with no invented UTC timestamp. `news_events` is the normalized event/revision projection used by the existing Calendar collection; complete snapshots retain the authoritative coverage and provenance context. Snapshot event counts count included revision records, not necessarily distinct event IDs.

Read-only APIs:

- `GET /api/calendar/status?source=manual_calendar` returns missing, rejected, stale, unverified, corrupt/unavailable or available-manual-snapshot status with import identity and metadata. Database/schema failures return 503. Availability does not mean that every pair is clear or that a live feed is connected.
- `GET /api/calendar/assessment?source=manual_calendar&base=EUR&quote=USD` returns current currency-specific restrictions and reasons. Provider failures return a restricted assessment. No caller-supplied historical clock or market-stability assertion is accepted by this HTTP endpoint. Without a verified market-stability producer it waits conservatively even if the calendar windows are otherwise clear.

Both API families remain execution-ineligible. The application-wide health response continues to report calendar unavailable while genuine calendar and market producers are unconfigured. The event collection can display permitted imported revisions, and the dedicated Overview/Calendar safety panel now presents availability and reasons. No genuine calendar data has been imported.

Schema revision `0007_calendar` adds import-attempt storage and explicit known/released/unknown-time event metadata. Legacy event rows receive no fabricated known/release timestamps or verification proof. Downgrading the scheduled-time column to NOT NULL is intentionally refused by PostgreSQL if unknown-time rows remain; no replacement timestamps are generated.

## Dashboard calendar safety panel

Overview now shows a compact calendar safety summary. Economic Calendar shows source availability, pair-specific reasons, snapshot retrieval time, event-revision count, restriction windows, latest import and check time. Select EUR/USD, GBP/USD or USD/JPY to assess news relevance; these selections are standardized calendar currencies, not executable broker symbols or prices.

The panel reads the status and assessment APIs for the default `manual_calendar` source. It refreshes every 30 seconds while visible, rechecks when the tab becomes visible and supports Check again/global Refresh. Changing the pair or refreshing cancels obsolete requests and hides mismatched prior results. Failed or malformed responses show an unavailable/blocking state. Missing event counts remain Unavailable instead of being displayed as zero. A source snapshot alone cannot clear the panel when the restriction assessment disagrees. No browser action here imports a file, approves trading or closes positions.

Verification for this UI increment: nine dashboard tests passed, with formatting, typecheck and production build passing. Browser checks at 1200-pixel desktop and 390-pixel mobile widths showed no horizontal overflow, correct USD/JPY selection, a blocking unavailable state during a temporary browser-only request failure and recovery after retry. The test override was removed; the actual source remains MISSING. No synthetic calendar data was added to the application. Python code was unchanged by this UI increment; its preceding full suite had 234 passing tests.

## Calendar-derived persistent risk input

`services.news.approval.assess_with_calendar` is the supported calendar-backed entry point to `PersistentRiskManager`. It accepts order/account/position/market/contract/strategy evidence, a stored calendar source/archive, policy and aware clock. It does not accept a caller-supplied NewsEvidence override. It does not create orders or enable execution.

The producer reads one bound stored snapshot and derives pair currencies from contract metadata. It checks market/contract identity, freshness and session state, measures spread in broker tick units, and consumes the market evidence's abnormal-volatility flag. Unknown or abnormal stability blocks under the default extended policy; no stable-market assertion is invented. The central risk evaluator independently retains its own quote, contract, news, margin, exposure, model, stop, mode and kill-switch checks.

Derived NewsEvidence records source, semantic snapshot hash, raw artifact hash, calendar import ID, policy hash, assessment time, reason codes and a strict expiry. A clear assessment expires at the earliest of snapshot expiration, configured news age, coverage-horizon exhaustion, stability-evidence expiry or the next relevant restriction boundary. A future lower-impact scheduled event also expires the assessment at its scheduled time, because an unverified passed release must then be reassessed. The central evaluator includes this deadline in approval expiry and rejects reused expired/future assessments. These fields bind the request fingerprint and are retained with the assessment diagnostics in the private risk decision record.

Calendar/file processing occurs before persistent risk locks. Elapsed provider time advances the effective risk clock so delayed reads cannot preserve stale quote eligibility. Inside the risk transaction, a bounded latest-import metadata query takes the same per-source advisory lock as the importer. A rejected, changed, unavailable or future import identity invalidates the in-flight assessment. The source lock is held through the decision transaction, preventing a refresh from changing that identity during final persistence. No filesystem reads or provider calls occur while these risk locks are held.

Missing/corrupt calendar data produces no trusted news evidence. The persistent manager still records a rejected decision with calendar reason codes where its required database/signal context is available. Assessment failures and database failures never return a usable approval. Existing positions are not closed by this news policy.

Legacy low-level `PersistentRiskManager.assess` remains available for trusted internal/offline evidence and tests. It is not an HTTP approval endpoint. Future integrated trading producers must call the calendar-backed entry point rather than constructing verification flags from browser input. Source-verification attestations are declarations, not independent feed authentication. No approved news-specific strategy exists, so the producer cannot select or invent one.

Verification for this increment: 241 Python tests and nine dashboard tests passed, with lint/format, strict typing, dependency checks and production build passing. Tests cover precise pre-window expiry, unknown stability, source failure without a second fetch, persisted snapshot/policy provenance, missing-calendar rejection and a failed refresh racing the risk decision. All approving fixtures use synthetic evidence in the isolated test database and restore the safety state afterward; the development application has no genuine news clearance or broker connection.
