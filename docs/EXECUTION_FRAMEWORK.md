# Execution framework

The persistence tables for trade requests, order transitions and execution reports exist from Phase 2. This module is the missing service layer around them.

It records an intent after a persisted risk decision, authenticates a short-lived demo command envelope, refuses dispatch, and treats unknown broker outcomes as ambiguous. It does not send orders, arm a Windows execution channel, or unlock live trading.

## States

`RECORDED` / `RISK_REJECTED` / `DISPATCH_BLOCKED` / `AWAITING_DISPATCH` / `DISPATCH_REFUSED` / `DISPATCHED` / `AMBIGUOUS` / `RECONCILING` / `RESOLVED_FILL` / `RESOLVED_NO_FILL` / `STILL_AMBIGUOUS` / `BROKER_ACKNOWLEDGED` / `FILLED` / `REJECTED_BY_BROKER`.

Illegal edges include retrying `DISPATCHED`, moving from `AMBIGUOUS` back to dispatch, and filling a locked request. `LIVE_LOCKED` and every non-`DEMO` runtime record `DISPATCH_BLOCKED`. `DEMO` records `AWAITING_DISPATCH` and still cannot send until a separate, reviewed arming procedure exists. That procedure is not implemented.

## Commands

`DEMO_EXECUTION_COMMAND` envelopes are HMAC-authenticated, expire in at most ten seconds, reject replays of the same command ID, and cannot be constructed with `LIVE` or `channel_armed=true`. The Windows handler verifies the envelope and returns `CHANNEL_NOT_ARMED` without calling MetaTrader.

## Recovery

A claimed send with no broker acknowledgement becomes `AMBIGUOUS`, engages the emergency stop, and forbids retry. Inventory review may resolve fill vs no-fill. Resolution remains `reconciliation: UNVERIFIED`.

```sh
.venv/bin/python scripts/execution_intent.py record --command-id UUID
.venv/bin/python scripts/live_readiness.py
```
