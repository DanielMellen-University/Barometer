# Barometer CLI contract

Barometer does not probe anything by default. `barometer`, `barometer --help`, and `barometer -h` print usage. `barometer --version` prints the Barometer and pinned Blood versions.

```text
barometer probe tcp IPV4 PORT TIMEOUT_MS [COUNT]
barometer probe udp IPV4 PORT TIMEOUT_MS [COUNT]
barometer probe dns NAME TIMEOUT_MS [COUNT]
```

Choose a destination you own or are authorized to monitor. TCP and UDP each take one numeric IPv4 unicast address and port 1–65535. There is no hostname fallback, range, broadcast or discovery mode. TCP times the connection handshake and immediately closes it. UDP sends one `barometer-probe-v1` datagram per attempt and requires exactly that payload back from the selected endpoint. UDP needs an existing echo responder you control; Barometer does not start one.

DNS takes one ASCII hostname and times the operating system’s resolver in a supervised child of the same Linux executable. This includes tool overhead and a cache or host-file result; it is not a measurement of any specific upstream server. The child deadline has no fallback that could continue unbounded.

A timeout must be 1–2,000 ms. A missing count means one attempt. Counts of 2–4 repeat only the same selected target, with 100 ms between completed rounds. A one-shot success reports `latency_ms` and exits 0; a timeout exits 3; another measurement failure exits 4. Invalid arguments exit 2 before network I/O. A window exits 0 if at least one sample succeeded, 3 if every attempt timed out, or 4 if it had no successes and any other failure.

A repeated window reports attempted, successful and lost counts; loss percentage; and the minimum, mean, and maximum successful latency. Jitter is the mean absolute gap between consecutive successful latencies in acquisition order, ignoring lost attempts. Missing latency and jitter are `n/a`, not fake zeros. The internal round runner accepts at most four explicit requests and keeps results in input order.

Probes and their bounded repeats are foreground only. This stage does not configure targets, run a monitoring service, store history, capture network traffic, or run a dashboard.
