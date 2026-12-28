# Dashboard read model (BM-008, partial)

The internal `barometer.dashboard_model` is a pure projection, not an HTTP
server. It does not read or write history files, inspect Wi-Fi or start probes.
Its tests construct synthetic samples in memory. No CLI behavior changes.

- Probe responses use an opaque, caller-assigned numeric target ID, not a
  label, host address, or path. They distinguish absent history, a recorded
  loss, and a successful zero latency. Current status takes the last stored
  observation when sample timestamps tie.
- Wi-Fi points contain just the timestamp, numeric signal, and numeric quality.
  Missing signal or quality stays absent. Source labels and adapter/network
  identifiers cannot be serialized by these models.
- Probe and Wi-Fi history select the half-open interval `[from, until)`, at most
  90 days. Each preserves source order and returns at most 256 matching points,
  with `truncated` true only when another matching point exists.
- The method summary reflects observed ICMP or TCP; a TCP history row does not
  establish why a fallback happened. Configuration summaries contain only
  timing, retention, counts and an enabled flag.

The localhost `@derive(http.Api)` transport, static asset routing, history-store
integration and ephemeral-port end-to-end tests are not implemented in this
partial change. The pinned upstream HTTP dependency requires explicit direct
and transitive permissions, plus pinned dependency preparation compatible with
clean offline verification. No permission, dependency, or CI change is made
here. This partial model does not satisfy BM-008's HTTP acceptance criteria.

Run the existing `scripts/verify.sh` with the pinned native toolchain to check
these in CI. The isolated pure cases are also testable without a native linker:

```sh
BLOOD_TOOLCHAIN_AUTO=0 BLOOD_OFFLINE=1 BLOOD_CALLS=off \
  BLOOD_NO_VERDICT_CACHE=1 blood test -k 'dashboard ' --engine vm
```
