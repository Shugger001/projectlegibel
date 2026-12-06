# Local startup and bounded service recovery

After dependencies and Tailscale pairing are installed, use `Start-Legibel.command`
on the Mac, or run:

```text
.venv/bin/python scripts/legibel.py start
.venv/bin/python scripts/legibel.py status
.venv/bin/python scripts/legibel.py stop
```

First setup requires `start --peer WINDOWS_TAILSCALE_IP`. The peer address and
resolved Node/PostgreSQL tool locations are saved privately under `.local/runtime`.
No broker passwords, pairing secrets, risk settings or baseline amounts are copied
into that configuration. Existing `.env`, pairing, baseline and evidence files
are preserved. The project-owned PostgreSQL cluster is started using its existing
marker/peer-auth safeguards and migrations are applied without resetting data.

The supervisor launches only the local API (127.0.0.1:8000), dashboard
(127.0.0.1:5173 with strict port), and receiver on the configured Mac Tailscale
IPv4 address/port 8787. Occupied ports block startup; unrelated processes are never
stopped to free them. Tailscale sign-in or network settings are not changed.
A machine without the paired Tailscale address needs operator attention.

Child processes run in supervisor-owned groups. Crashes trigger serial restarts
with exponential backoff capped at 30 seconds. Five consecutive failures stop
retries; a stable minute resets the consecutive-failure counter. Port conflicts
are reported rather than killed. A filesystem lock prevents duplicate supervisors.
Status requires a current heartbeat and matching supervisor process/run token;
process existence alone does not prove service readiness. The API readiness check
and local listeners must respond before status reports RUNNING. This is local
process health, not broker connectivity, quote freshness or trading readiness.

`stop` signals only a matching project supervisor with its saved unique run token;
that supervisor terminates only child groups it created. A stale PID file pointing
at another process cannot stop it. Graceful shutdown is attempted before bounded
termination of owned children. PostgreSQL and all baseline, audit and evidence
files remain intact. A forcibly killed supervisor can leave listeners behind;
startup then fails safely instead of adopting or killing them automatically.

The supervisor is a local development process, not a login item, launch agent or
production service. It does not automatically survive a Mac reboot, user logout
or forced app/process cleanup. Run the launcher again afterward. No macOS login
or security settings are installed or changed. Operational logs are private under
`.local/runtime`; maintain their disk usage separately from financial evidence.
The supervisor itself is not automatically restarted by another daemon.

The System health page shows current supervision state, listener status and
recovery counts through a read-only endpoint. It exposes no start/stop control.
No service state, restart or startup changes execution eligibility, the emergency
stop, reconciliation status, broker account or Algo Trading setting. Keep Algo
Trading off and the Windows sender running independently.

On macOS, a supervisor-owned `caffeinate` process prevents idle sleep while the
supervisor runs. It ends on stop or supervisor exit; no persistent power setting
is changed. Closing the lid, logging out, rebooting or system-enforced sleep is
not overridden. Stop Legibel when it no longer needs to stay awake.
