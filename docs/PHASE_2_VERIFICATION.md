# Phase 2 — dashboard and persistence

Implemented and verified on 2026-11-03. This phase adds dashboard surfaces and storage contracts, not trading execution.

## Dashboard

Eight hash-linked views are available: overview, market monitor, economic calendar, trading activity, risk management, strategy laboratory, settings and system health. They share the locked-mode banner, manual refresh, request timeout, last-check time, browser timezone formatting, navigation and reusable collection/empty/error components.

Each page reads PostgreSQL through the API. Collections show exact decimal strings, explicit null/unavailable values, stored-record counts and bounded ID-cursor pagination. Current broker-dependent metrics remain unavailable; stored observations never establish a live connection. Paper, demo and live record modes remain explicit. No seed data was inserted into the development database.

Settings are intentionally read-only. The page distinguishes configured risk targets from implemented enforcement. Live activation, strategy/model activation, news-clearance decisions, account login, configuration editing and emergency-stop actions are not available. These need authenticated, confirmed, audited implementations before execution exists. No inert control is presented as functional.

## Persistence and API

Migration `0002_domain` adds 17 tables alongside the existing system-event table. See [data models](DATA_MODELS.md). It uses explicit stable SQL types and preserves the foundation table. SQLAlchemy writes require aware UTC-convertible timestamps and finite Decimal financial values; financial binary floats are refused. PostgreSQL also enforces the declared foreign keys, unique keys and check constraints. Direct SQL can bypass ORM type validation; future ingestion must use validated contracts and must not treat persistence as trading authorization. Dashboard serialization rejects non-finite persisted monetary values.

- `GET /api/views/{name}` returns only the collections for a known dashboard page and a public configuration allowlist.
- `GET /api/records/{name}?limit=20&before=<id>` returns a bounded page of explicitly projected fields. Limits must be 1–100; cursors must be positive integers. Records are ordered by descending storage ID, not economic-event schedule or broker position-open state.
- All data reads verify the expected migration. Missing database/schema returns a sanitized HTTP 503, not a successful empty response.
- `/health/ready` now requires `0002_domain`. HTTP 200 still means foundation readiness only; trading eligibility is always false.
- Internal account references, database URLs, arbitrary strategy configuration blobs, broker credentials and user identities are not exposed through dashboard collections. User preferences have storage but no public editing or user-selection endpoint yet.

The localhost API currently serves trusted local read-only access. Production authentication/authorization and deployment are not implemented. Vite proxies both `/health` and `/api` during development; the static production build requires a separately configured reverse proxy.

## Verification evidence

Final `scripts/verify.py` run passed:

- 25 Python tests: foundation validation/failure checks, all dashboard read endpoints, full domain persistence roundtrip, exact Decimal serialization, null economic values, duplicate-command and invalid-record rejection, bounded cursor pagination, migration downgrade/reapply, preservation of the foundation table, schema drift detection, and non-finite/binary-float refusal.
- 5 frontend tests: execution remains false, unavailable values do not become zero, decimal precision survives display, error responses do not parse as empty collections, and malformed configuration responses are rejected.
- Python lint, formatting and strict type checks; dependency consistency; frontend formatting, strict TypeScript and production build.

Browser checks used the running localhost backend and real development database. All eight pages loaded with no data-loading alerts and LIVE_LOCKED. Desktop and 390-pixel mobile checks found no horizontal document overflow. No fabricated market/account data appeared. With only the project database stopped, readiness and view endpoints returned 503, the screen showed a records-loading error, and successful empty collection panels were absent. Restarting the database restored the page without unlocking trading.

## Remaining phases

Historical market ingestion/validation is next (Phase 3). Strategy, independent risk approval and kill switch, backtests, offline ML, permitted calendar ingestion, Windows MT5 integration, reconciliation and real demo trading remain unimplemented. This phase's persisted lifecycle rows do not enforce an execution state machine. No strategy validation, broker connectivity, win rate or profitability is claimed.
