"""Exercise only 127.0.0.1 through the installed native ping/fallback entry point."""

import errno
import os
from pathlib import Path
import re
import select
import socket
import subprocess
import sys

EXE = Path(sys.argv[1]).resolve(strict=True)
LOOPBACK = "127.0.0.1"
FALLBACK = "ICMP unavailable; TCP fallback\n"


def run(*args):
    return subprocess.run(
        [str(EXE), *args], check=False, capture_output=True,
        text=True, timeout=4, env={},
    )


def has_ping_socket():
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_ICMP):
            # Test admission only; this independent compatibility check sends no packet.
            return True
    except OSError as exc:
        if exc.errno in {errno.EPERM, errno.EACCES, errno.EAFNOSUPPORT,
                         errno.EPROTONOSUPPORT, errno.ENOSYS}:
            return False
        raise


def receive_tcp(listener):
    connection, address = listener.accept()
    with connection:
        assert address[0] == LOOPBACK
        connection.settimeout(1)
        assert connection.recv(1) == b""


assert os.geteuid() != 0, "live fixture must be unprivileged"
icmp_allowed = has_ping_socket()
method = "icmp" if icmp_allowed else "tcp"

with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as owned:
    owned.bind((LOOPBACK, 0))
    owned.listen(4)
    owned.settimeout(1)
    port = str(owned.getsockname()[1])
    single = run("probe", "ping", LOOPBACK, port, "650")
    assert single.returncode == 0, single
    assert re.fullmatch(rf"success latency_ms=[0-9]+\.[0-9]{{3}} method={method}\n", single.stdout), single
    assert single.stderr == ("" if icmp_allowed else FALLBACK), single
    if icmp_allowed:
        assert not select.select([owned], [], [], 0)[0], "admitted ICMP must not connect to the fallback port"
    else:
        receive_tcp(owned)
    for args in (
        ("probe", "ping", LOOPBACK, "0", "100"),
        ("probe", "ping", "127.0.0.0/8", port, "100"),
        ("probe", "ping", LOOPBACK, port, "0"),
        ("probe", "ping", LOOPBACK, port, "100", "5"),
        ("probe", "ping", LOOPBACK, "100"),
    ):
        rejected = run(*args)
        assert rejected.returncode == 2 and not rejected.stdout, rejected
        assert rejected.stderr == "Invalid ping arguments. Run barometer --help.\n", rejected
    assert not select.select([owned], [], [], 0)[0], "invalid inputs must not connect"

print(f"native ping: owned loopback method={method}, startup fallback policy and invalid-input guards passed")

with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as owned:
    owned.bind((LOOPBACK, 0))
    owned.listen(4)
    owned.settimeout(1)
    port = str(owned.getsockname()[1])
    window = run("probe", "ping", LOOPBACK, port, "650", "2")
    assert window.returncode == 0, window
    assert window.stdout.startswith(f"method={method} samples=2 succeeded=2 lost=0 "), window
    assert "jitter_ms=n/a" not in window.stdout, window
    assert window.stderr == ("" if icmp_allowed else FALLBACK), window
    if icmp_allowed:
        assert not select.select([owned], [], [], 0)[0], "ICMP window must not open fallback TCP"
    else:
        receive_tcp(owned)
        receive_tcp(owned)

with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as reserved:
    reserved.bind((LOOPBACK, 0))  # A stable owned port without a listener.
    result = run("probe", "ping", LOOPBACK, str(reserved.getsockname()[1]), "500")
    if icmp_allowed:
        assert result.returncode == 0 and "method=icmp" in result.stdout and not result.stderr, result
    else:
        assert (result.returncode, result.stdout, result.stderr) == (4, "failure method=tcp\n", FALLBACK), result

print("native ping window: stable method, two observations and reserved-port behavior passed")
