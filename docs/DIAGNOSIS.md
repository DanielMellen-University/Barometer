# Offline diagnosis module

BM-010's fixture-only module reads bounded slices of numeric raw history
in memory. It does not read files, acquire probes, inspect the host, or
expose a CLI, HTTP endpoint, or dashboard. Its entry point stays internal
until the dashboard's data contract is available. The module's native
tests are discovered by the existing `sh scripts/verify.sh` command.

## Evidence rules

- **Router:** Router ICMP/TCP is slow or lost and Wi-Fi was measured as
  healthy in the same round.
- **Wi-Fi:** Weak measured Wi-Fi accompanies a degraded router probe.
  Weak signal by itself is reported separately, not as proof of lag.
- **Upstream:** The router answers normally, every measured internet
  attempt is degraded, and at least two distinct IPv4 hosts agree.
  That suggests a shared upstream path; it does not identify an ISP or
  prove it caused the problem.
- **DNS:** A lookup was slow or failed while measured router and internet
  probes answered normally. One lookup failure does not mean all DNS
  services are down.
- **Undetermined:** Missing or mixed evidence is not enough to attribute
  a cause. The report still includes the observed numbers.

Fixed inclusive slow thresholds are 100 ms for the router, 250 ms for
internet probes, and 500 ms for DNS. Weak Wi-Fi means measured signal at
or below -75 dBm or link quality at or below 35%. These are heuristics,
not a baseline model. No observation is treated as successful or lost
merely because it is absent.

## Times and scope of an event

The module accepts up to 4,096 chronologically ordered raw samples.
History rows with the same timestamp form one measurement round. It
ignores UDP, validates the stored label and numeric ranges, and rejects
duplicate same-round target/method-role observations (including an
ICMP-to-TCP duplicate) instead of counting them as corroboration.
Within internet evidence, different recorded fallback ports and methods
for the same IPv4 host still count as recorded attempts but only one
host. Only canonical IPv4 labels that meet the agent's target policy
can corroborate a failure. Opaque or non-target labels still count as
observed attempts, but cannot establish a host. DNS identity stays separate.
Rolled-up summaries are not raw rounds and must not be passed into the
diagnosis. Reports contain no target or interface labels.

Each event gives the first and last anomalous observation in UTC and the
number of observations. Only adjacent observations with the same
finding and likely source can join, and never across a gap larger than
the caller's allowed cadence gap (1 to 7,200 seconds). An intervening
round with no finding, a change in finding or source, or too large a gap
starts a new event. The end time is the last observed anomaly, not a
claimed recovery time. An outage describes the recorded internet probes
in a round, not every destination on the internet. It takes losses on
at least two recognized internet hosts, or a lost router probe plus
loss on at least one recognized internet host; all recorded internet
attempts must fail.

Measurements include lost and slow probe counts, the largest reply time
when one was measured, and the weakest observed Wi-Fi signal or quality
when available. No claim about downloads, real device identity, or other
application activity is inferred.
