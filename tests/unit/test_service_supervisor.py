import signal
import socket
import subprocess
import sys
import time
from uuid import uuid4

from scripts import legibel


def free_port():
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def wait_exit(process):
    process.wait(timeout=3)


def test_occupied_port_never_launches_or_stops_someone_elses_service(tmp_path):
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        port = listener.getsockname()[1]
        service = legibel.Managed(
            legibel.Spec(
                "TEST_ONLY",
                (sys.executable, "-c", 'raise RuntimeError("must not start")'),
                "127.0.0.1",
                port,
            ),
            tmp_path,
        )
        service.tick(time.monotonic())
        assert service.process is None and service.state == "PORT_UNAVAILABLE"
        service.close()
        assert listener.getsockname()[1] == port


def test_crash_is_restarted_with_backoff_and_bounded_retries(tmp_path):
    service = legibel.Managed(
        legibel.Spec("TEST_ONLY", (sys.executable, "-c", "pass"), "127.0.0.1", free_port()),
        tmp_path,
    )
    try:
        now = time.monotonic()
        service.tick(now)
        first = service.process
        assert first is not None
        wait_exit(first)
        service.tick(now + 0.1)
        assert service.process is None and service.restarts == 1
        service.tick(now + 0.2)
        assert service.process is None
        service.tick(now + 1.2)
        assert service.process is not None and service.process.pid != first.pid
        for _ in range(5):
            if service.process is not None:
                wait_exit(service.process)
            now += 40
            service.tick(now)
            now += 40
            service.tick(now)
        assert service.state == "RESTART_LIMIT" and service.process is None
    finally:
        service.close()


def test_stop_ignores_pid_file_pointing_at_unrelated_process(tmp_path, monkeypatch):
    unrelated = subprocess.Popen(
        [sys.executable, "-c", "import time; time.sleep(30)"], start_new_session=True
    )
    try:
        monkeypatch.setattr(
            legibel, "read_state", lambda: {"pid": unrelated.pid, "run_id": str(uuid4())}
        )
        legibel.stop()
        assert unrelated.poll() is None
    finally:
        unrelated.send_signal(signal.SIGTERM)
        unrelated.wait(timeout=3)


def test_graceful_close_stops_only_the_owned_process_group(tmp_path):
    service = legibel.Managed(
        legibel.Spec(
            "TEST_ONLY",
            (sys.executable, "-c", "import time; time.sleep(30)"),
            "127.0.0.1",
            free_port(),
        ),
        tmp_path,
    )
    service.tick(time.monotonic())
    process = service.process
    assert process is not None
    service.close()
    assert process.poll() is not None and service.state == "STOPPED"


def test_recently_closed_server_socket_can_be_reused_without_taking_an_active_listener():
    server = socket.socket()
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind(("127.0.0.1", 0))
    server.listen()
    port = server.getsockname()[1]
    assert legibel.available("127.0.0.1", port) is False
    client = socket.create_connection(("127.0.0.1", port))
    connection, _ = server.accept()
    connection.shutdown(socket.SHUT_RDWR)
    connection.close()
    client.close()
    server.close()
    assert legibel.available("127.0.0.1", port) is True


def test_child_uses_its_service_directory(tmp_path):
    filename = f"supervisor-test-{uuid4()}.txt"
    service = legibel.Managed(
        legibel.Spec(
            "TEST_ONLY",
            (
                sys.executable,
                "-c",
                f"from pathlib import Path; Path({filename!r}).write_text(str(Path.cwd()))",
            ),
            "127.0.0.1",
            free_port(),
            tmp_path,
        ),
        tmp_path / "logs",
    )
    try:
        service.tick(time.monotonic())
        assert service.process is not None
        service.process.wait(timeout=3)
        assert (tmp_path / filename).read_text() == str(tmp_path)
    finally:
        service.close()
        (legibel.ROOT / filename).unlink(missing_ok=True)


def test_api_readiness_alone_does_not_claim_dashboard_readiness(monkeypatch):
    import io

    class Opener:
        page = b"404 unrelated page"

        def open(self, url, **kwargs):
            return io.BytesIO(
                b'{"status":"ready","trading_eligible":false}'
                if url.endswith("/health/ready")
                else self.page
            )

    opener = Opener()
    monkeypatch.setattr(legibel, "build_opener", lambda *_: opener)
    assert legibel.health() is False
    opener.page = b'<title>Legibel</title><div id="root"></div>'
    assert legibel.health() is True
