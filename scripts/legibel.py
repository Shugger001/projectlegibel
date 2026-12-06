"""Project-owned local service supervisor. No trading or broker configuration changes."""

import argparse
import fcntl
import ipaddress
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.request import ProxyHandler, build_opener
from uuid import UUID, uuid4

ROOT = Path(__file__).resolve().parents[1]
LOCAL = ROOT / ".local/runtime"
STATE = LOCAL / "state.json"
PYTHON = ROOT / ".venv/bin/python"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


@dataclass(frozen=True)
class Spec:
    name: str
    argv: tuple[str, ...]
    host: str
    port: int
    directory: Path = ROOT


def available(host: str, port: int) -> bool:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            probe.bind((host, port))
        return True
    except OSError:
        return False


def listening(host: str, port: int) -> bool:
    try:
        with socket.create_connection((host, port), timeout=0.2):
            return True
    except OSError:
        return False


def owns_supervisor(pid: int, token: str) -> bool:
    try:
        if pid <= 1 or str(UUID(token)) != token:
            return False
        result = subprocess.run(
            ["ps", "-ww", "-p", str(pid), "-o", "command="],
            capture_output=True,
            text=True,
            timeout=2,
        )
        command = result.stdout
        return (
            result.returncode == 0
            and str(ROOT / "scripts/legibel.py") in command
            and " serve " in command
            and f"--run-id {token}" in command
        )
    except Exception:
        return False


def read_state() -> dict[str, Any] | None:
    try:
        if STATE.stat().st_size > 128 * 1024:
            return None
        value = json.loads(STATE.read_bytes())
        return value if isinstance(value, dict) else None
    except Exception:
        return None


def write_state(value: dict[str, Any]) -> None:
    temporary = LOCAL / "state.tmp"
    with temporary.open("w") as handle:
        json.dump(value, handle)
        handle.flush()
        os.fsync(handle.fileno())
    temporary.replace(STATE)


def public_status() -> dict[str, Any]:
    value = read_state()
    unknown: dict[str, Any] = {
        "phase": "NOT_MANAGED",
        "checked_at": None,
        "services": {},
        "execution_eligible": False,
    }
    if value is None:
        return unknown
    try:
        updated = datetime.fromisoformat(value["checked_at"])
        current = datetime.now(UTC)
        if (
            not owns_supervisor(value["pid"], value["run_id"])
            or not 0 <= (current - updated).total_seconds() <= 15
        ):
            return {**unknown, "phase": "STOPPED_OR_STALE", "checked_at": value.get("checked_at")}
        return {
            "phase": value["phase"],
            "checked_at": value["checked_at"],
            "services": value["services"],
            "execution_eligible": False,
        }
    except Exception:
        return unknown


def stop_group(process: subprocess.Popen[bytes]) -> None:
    # Only Popen objects created by this supervisor reach this function.
    try:
        os.killpg(process.pid, signal.SIGTERM)
    except ProcessLookupError:
        return
    deadline = time.monotonic() + 4
    while time.monotonic() < deadline:
        process.poll()
        try:
            os.killpg(process.pid, 0)
        except ProcessLookupError:
            process.wait(timeout=2)
            return
        except PermissionError:
            # Some macOS process-group checks race with group teardown. Reap
            # only our existing Popen child; never signal a replacement group.
            process.wait(timeout=4)
            return
        time.sleep(0.05)
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    process.wait(timeout=2)


class Managed:
    def __init__(self, spec: Spec, logs: Path):
        self.spec = spec
        self.logs = logs
        self.process: subprocess.Popen[bytes] | None = None
        self.restarts = 0
        self.failures = 0
        self.retry_at = 0.0
        self.started = 0.0
        self.state = "STARTING"

    def tick(self, now: float) -> None:
        if self.process is not None:
            if self.process.poll() is None:
                self.state = "RUNNING"
                if now - self.started >= 60:
                    self.failures = 0
                return
            stop_group(self.process)
            self.process = None
            self.failures += 1
            self.restarts += 1
            self.retry_at = now + min(30, 2 ** min(self.failures - 1, 5))
            self.state = "RECOVERING"
        if self.failures >= 5:
            self.state = "RESTART_LIMIT"
            return
        if now < self.retry_at:
            return
        if not available(self.spec.host, self.spec.port):
            self.state = "PORT_UNAVAILABLE"
            self.retry_at = now + 5
            return
        self.logs.mkdir(mode=0o700, parents=True, exist_ok=True)
        with (self.logs / f"{self.spec.name}.log").open("ab") as log:
            self.process = subprocess.Popen(
                self.spec.argv,
                cwd=self.spec.directory,
                stdin=subprocess.DEVNULL,
                stdout=log,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
        self.started = now
        self.state = "STARTING"

    def close(self) -> None:
        if self.process is not None:
            stop_group(self.process)
            self.process = None
        self.state = "STOPPED"

    def summary(self) -> dict[str, Any]:
        return {
            "state": self.state,
            "restarts": self.restarts,
            "listening": listening(self.spec.host, self.spec.port),
        }


def specs(peer: str) -> list[Spec]:
    from services.mt5_bridge.transport import Pairing

    if ipaddress.ip_address(peer) not in ipaddress.ip_network("100.64.0.0/10"):
        raise ValueError("A private Windows Tailscale IPv4 address is required")
    pairing = Pairing.model_validate_json((ROOT / ".local/bridge/pairing.json").read_bytes())
    from urllib.parse import urlsplit

    host = str(urlsplit(pairing.endpoint).hostname)
    node = shutil.which("node")
    if node is None and (LOCAL / "config.json").is_file():
        saved = json.loads((LOCAL / "config.json").read_bytes()).get("node")
        if isinstance(saved, str) and Path(saved).is_absolute() and Path(saved).is_file():
            node = saved
    if node is None:
        raise ValueError("Node runtime unavailable")
    return [
        Spec(
            "api",
            (
                str(PYTHON),
                "-m",
                "uvicorn",
                "apps.api.main:create_app",
                "--factory",
                "--host",
                "127.0.0.1",
                "--port",
                "8000",
                "--no-access-log",
            ),
            "127.0.0.1",
            8000,
        ),
        Spec(
            "dashboard",
            (
                node,
                str(ROOT / "apps/dashboard/node_modules/vite/bin/vite.js"),
                "--host",
                "127.0.0.1",
                "--port",
                "5173",
                "--strictPort",
            ),
            "127.0.0.1",
            5173,
            ROOT / "apps/dashboard",
        ),
        Spec(
            "receiver",
            (
                str(PYTHON),
                "-m",
                "services.mt5_bridge.receiver",
                "--pairing",
                str(ROOT / ".local/bridge/pairing.json"),
                "--journal",
                str(ROOT / ".local/bridge/telemetry.sqlite"),
                "--peer",
                peer,
            ),
            host,
            8787,
        ),
    ]


def health() -> bool:
    try:
        opener = build_opener(ProxyHandler({}))
        with opener.open("http://127.0.0.1:8000/health/ready", timeout=1) as response:
            value = json.loads(response.read(16384))
        if value.get("status") != "ready" or value.get("trading_eligible") is not False:
            return False
        with opener.open("http://127.0.0.1:5173/", timeout=1) as response:
            page = response.read(16384).decode("utf-8")
        return 'id="root"' in page and "Legibel" in page
    except Exception:
        return False


def serve(token: str, peer: str) -> None:
    os.umask(0o077)
    LOCAL.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (LOCAL / "supervisor.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit("A supervisor is already running") from None
        stop = False

        def stopping(*_: object) -> None:
            nonlocal stop
            stop = True

        signal.signal(signal.SIGTERM, stopping)
        signal.signal(signal.SIGINT, stopping)
        children: list[Managed] = []
        sleep_guard: subprocess.Popen[bytes] | None = None

        def report(phase: str) -> None:
            write_state(
                {
                    "run_id": token,
                    "pid": os.getpid(),
                    "checked_at": datetime.now(UTC).isoformat(),
                    "phase": phase,
                    "services": {child.spec.name: child.summary() for child in children},
                    "execution_eligible": False,
                }
            )

        try:
            configured = specs(peer)
            if any(not available(s.host, s.port) for s in configured):
                report("BLOCKED_PORTS")
                return
            report("PREPARING_DATABASE")
            environment = dict(os.environ)
            if (LOCAL / "config.json").is_file():
                saved = json.loads((LOCAL / "config.json").read_bytes()).get("pg_bin")
                if (
                    isinstance(saved, str)
                    and Path(saved).is_absolute()
                    and (Path(saved) / "pg_ctl").is_file()
                ):
                    environment["PATH"] = saved + os.pathsep + environment.get("PATH", "")
            with (LOCAL / "startup.log").open("ab") as log:
                subprocess.run(
                    [str(PYTHON), str(ROOT / "scripts/database.py")],
                    cwd=ROOT,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    timeout=45,
                    check=True,
                    env=environment,
                )
                subprocess.run(
                    [str(PYTHON), "-m", "alembic", "upgrade", "head"],
                    cwd=ROOT,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    timeout=45,
                    check=True,
                    env=environment,
                )
            if stop:
                return
            children = [Managed(s, LOCAL / "logs") for s in configured]
            if sys.platform == "darwin":
                sleep_guard = subprocess.Popen(
                    ["/usr/bin/caffeinate", "-i", "-w", str(os.getpid())],
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    start_new_session=True,
                )
            next_check = 0.0
            ready = False
            while not stop:
                now = time.monotonic()
                for child in children:
                    child.tick(now)
                if now >= next_check:
                    ready = health()
                    next_check = now + 5
                phase = (
                    "RUNNING"
                    if ready
                    and all(
                        c.state == "RUNNING" and listening(c.spec.host, c.spec.port)
                        for c in children
                    )
                    else "NEEDS_ATTENTION"
                )
                report(phase)
                time.sleep(0.5)
        except Exception:
            report("STARTUP_OR_SUPERVISION_FAILED")
        finally:
            if sleep_guard is not None:
                stop_group(sleep_guard)
            for child in children:
                child.close()
            value = read_state()
            if stop or (value is not None and value.get("phase") in ("RUNNING", "NEEDS_ATTENTION")):
                report("STOPPED")


def start(peer: str | None) -> None:
    os.umask(0o077)
    LOCAL.mkdir(mode=0o700, parents=True, exist_ok=True)
    current = read_state()
    if current and owns_supervisor(current.get("pid", 0), current.get("run_id", "")):
        print(json.dumps(public_status()))
        return
    config_path = LOCAL / "config.json"
    if peer is None:
        if not config_path.exists():
            raise SystemExit("First start requires --peer WINDOWS_TAILSCALE_IP")
        peer = json.loads(config_path.read_bytes())["peer"]
    configured = specs(peer)  # Never rewrite bridge pairing or baseline.
    previous = json.loads(config_path.read_bytes()) if config_path.is_file() else {}
    pg = shutil.which("pg_ctl")
    config_path.write_text(
        json.dumps(
            {
                "peer": peer,
                "node": next(s.argv[0] for s in configured if s.name == "dashboard"),
                "pg_bin": str(Path(pg).parent) if pg else previous.get("pg_bin"),
            }
        )
    )
    token = str(uuid4())
    with (LOCAL / "supervisor.log").open("ab") as log:
        process = subprocess.Popen(
            [
                str(PYTHON),
                str(ROOT / "scripts/legibel.py"),
                "serve",
                "--run-id",
                token,
                "--peer",
                peer,
            ],
            cwd=ROOT,
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
    for _ in range(40):
        time.sleep(0.25)
        value = read_state()
        if value and value.get("run_id") == token:
            if value["phase"] in ("BLOCKED_PORTS", "STARTUP_OR_SUPERVISION_FAILED"):
                raise SystemExit(f"Startup blocked: {value['phase']}. See .local/runtime logs.")
            if owns_supervisor(value["pid"], token) and value["phase"] == "RUNNING":
                print("Legibel services are running. Trading remains locked.")
                print("Dashboard: http://127.0.0.1:5173/#overview")
                return
        if process.poll() is not None:
            break
    value = read_state()
    if value and value.get("run_id") == token and owns_supervisor(value["pid"], token):
        print("Legibel is still starting or needs attention. Check status and .local/runtime logs.")
        return
    raise SystemExit(
        "Startup did not complete. See .local/runtime logs; no unrelated services stopped."
    )


def stop() -> None:
    value = read_state()
    if not value or not owns_supervisor(value.get("pid", 0), value.get("run_id", "")):
        print("No owned supervisor is running; no processes stopped.")
        return
    os.kill(value["pid"], signal.SIGTERM)
    for _ in range(40):
        if not owns_supervisor(value["pid"], value["run_id"]):
            print("Managed services stopped. Database and saved evidence preserved.")
            return
        time.sleep(0.25)
    print("Graceful shutdown requested; check status again shortly.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["start", "status", "stop", "serve"])
    parser.add_argument("--peer")
    parser.add_argument("--run-id")
    args = parser.parse_args()
    if args.action == "start":
        start(args.peer)
    elif args.action == "stop":
        stop()
    elif args.action == "status":
        print(json.dumps(public_status()))
    else:
        if args.peer is None or args.run_id is None or str(UUID(args.run_id)) != args.run_id:
            raise SystemExit("Private supervisor parameters required")
        serve(args.run_id, args.peer)


if __name__ == "__main__":
    main()
