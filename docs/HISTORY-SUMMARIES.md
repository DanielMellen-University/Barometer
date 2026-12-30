# Offline history summaries (BM-011 preparation)

The isolated `barometer.history_summaries` module consumes values
supplied by the caller. It never opens the history directory, reads the
host time zone, or runs a probe. It remains private until the later
history, diagnosis, and dashboard integration.

## Input contract

- A point is a validated numeric BM-005-shaped sample plus the local UTC
  offset in minutes for that exact instant. The offset is supplied by
  the caller in the range −840 through +840, with no time-zone guessing.
  The caller must supply offsets for one local time policy across the
  batch, including both sides of daylight-saving transitions. The module
  accepts raw points only: it does not reconstruct point times or extrema
  from compacted storage bins.
- A lag start is a timestamp, the offset at that timestamp, and an operator
  target label. The caller must assign the target and consolidate the event
  before calling the module. Repeated target/start pairs make the batch
  invalid; the same timestamp for different targets is allowed. An absent
  lag list means coverage is unknown; a present list asserts complete
  lag-start coverage for the requested input scope. An event belongs to
  the period in which it started, not every period it overlaps. This module
  does not infer lag starts or classify outages.
- Labels are bounded operator grouping IDs, not paths or addresses
  resolved by this module. Each supplied row is checked before it enters
  a bucket. Up to 16,384 samples and 16,384 lag starts are accepted per
  batch. A malformed or oversized batch returns no partial report.

## Reporting semantics

Days are indexed from local 1970-01-01, with Monday as the first day of
each week. Bucket rows are grouped separately by target and period;
unobserved periods are not filled in. Consumers may sort the resulting
rows (the fixture module preserves the first insertion order). A repeated
wall-clock hour combines both sets of observed readings, while a skipped
hour contributes no invented observations.

Endpoint delay and DNS time count successful readings only. Their worst
values are largest measured delays. Wi-Fi signal and link quality use
their own measured denominators and their lowest measured values for worst.
Means truncate toward zero at presentation; exact totals and counts are
retained internally. A valid zero is not missing.

Average loss is total missed attempts / total attempts (endpoint and DNS,
never Wi-Fi), in basis points (one basis point is 0.01 percentage points).
Worst loss is the highest observed local-hour loss fraction; the result
retains actual attempts, misses, day and hour, even for sparse hours.
For a loss tie the hour with more attempts wins, then the earlier time.
Report views leave values unavailable when there were no measurements.

The optional signal finding compares the average dBm measured from 7 PM
to 10 PM with 7 AM to 6 PM for the same target and local day. Each side
needs at least three valid signal readings across at least two local
clock hours. The sentence reports only a measured difference: at least
8 dB weaker on at least two thirds of at least three comparable days
within the same week. No interpolation, causal attribution, or cross-week
pooling is performed.

## Verification and scope

Synthetic Blood tests cover weighted summaries, absence vs. zero, separate
latency and DNS, local midnight and week changes, both daylight-saving
clock transitions, observed-hour loss, explicit lag counts and cautious
signal findings. These tests are picked up by the existing native
`scripts/verify.sh` test command. No asset, package, workflow, or runtime
entry point was changed. The API, dashboard, and actual event/hour source
integration are not part of this draft.
