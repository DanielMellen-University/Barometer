"""Run the compiled Barometer only against owned loopback fixtures."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import re
import socket
import subprocess
import sys

EXE = Path(sys.argv[1]).resolve(strict=True)
LOOPBACK = "127.0.0.1"
LATENCY = re.compile(r"success latency_ms=[0-9]+\.[0-9]{3}\n\Z")


def run(*args):
    return subprocess.run(
        [str(EXE), *args],
        check=False,
        capture_output=True,
        text=True,
        timeout=4,
        env={},
    )


def success(result):
    assert result.returncode == 0, result
    assert not result.stderr, result
    assert LATENCY.fullmatch(result.stdout), result


with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as owned:
    owned.bind((LOOPBACK, 0))
    port = str(owned.getsockname()[1])
    before_listen = run("probe", "tcp", LOOPBACK, port, "500")
    assert (before_listen.returncode, before_listen.stdout) == (4, "failure\n"), before_listen
    owned.listen(2)
    success(run("probe", "tcp", LOOPBACK, port, "500"))
    owned.settimeout(1)
    connection, address = owned.accept()
    with connection:
        assert address[0] == LOOPBACK
        connection.settimeout(1)
        assert connection.recv(1) == b""


with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as owned:
    owned.bind((LOOPBACK, 0))
    owned.settimeout(2)
    port = str(owned.getsockname()[1])

    def echo():
        payload, sender = owned.recvfrom(32)
        assert sender[0] == LOOPBACK and payload == b"barometer-probe-v1"
        owned.sendto(payload, sender)

    with ThreadPoolExecutor(max_workers=1) as pool:
        replier = pool.submit(echo)
        success(run("probe", "udp", LOOPBACK, port, "500"))
        replier.result(timeout=2)

    lost = run("probe", "udp", LOOPBACK, port, "30")
    assert (lost.returncode, lost.stdout) == (3, "timeout\n"), lost
    lost_twice = run("probe", "udp", LOOPBACK, port, "30", "2")
    assert lost_twice.returncode == 3, lost_twice
    assert "samples=2 succeeded=0 lost=2 loss_pct=100" in lost_twice.stdout, lost_twice
    assert "jitter_ms=n/a" in lost_twice.stdout, lost_twice


# Fail before calling the resolver if this host does not source localhost from its file first.
hosts_order = next(
    line.partition(":")[2].split()
    for line in Path("/etc/nsswitch.conf").read_text().splitlines()
    if line.partition(":")[0].strip() == "hosts"
)
assert hosts_order[0] == "files", "test requires hosts-file-first resolution"
hosts = [
    line.partition("#")[0].split()
    for line in Path("/etc/hosts").read_text().splitlines()
]
assert any(row and row[0] == LOOPBACK and "localhost" in row[1:] for row in hosts)
success(run("probe", "dns", "localhost", "1200"))
repeated = run("probe", "dns", "localhost", "1200", "2")
assert repeated.returncode == 0, repeated
assert "samples=2 succeeded=2 lost=0" in repeated.stdout, repeated
assert "jitter_ms=n/a" not in repeated.stdout, repeated

for args in (
    ("probe", "tcp", "127.0.0.0/8", "42", "100"),
    ("probe", "udp", LOOPBACK, "42", "2010"),
    ("probe", "dns", "-option", "100"),
    ("probe", "dns", "localhost", "100", "5"),
    ("--barometer-resolver-child", "localhost"),
):
    invalid = run(*args)
    assert invalid.returncode == 2 and not invalid.stdout, invalid

print("native probes: owned loopback TCP success/refusal, UDP echo/loss, localhost DNS, and input guards passed")
