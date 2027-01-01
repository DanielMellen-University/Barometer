export const WINDOW_MINUTES = Object.freeze([2, 8, 20]);

export function rangeFor(nowMs, minutes) {
  if (!WINDOW_MINUTES.includes(minutes)) throw new Error("Unknown fixture window");
  // Preserve a well-defined half-open range and include a reading at snapshot time.
  const until = nowMs + 1;
  return { from: Math.max(0, until - minutes * 60_000), until };
}

export function readingsIn(readings, range) {
  return readings.filter(point => point.atMs !== null
    && point.atMs >= range.from && point.atMs < range.until);
}

export function sharedScale(hosts, range) {
  let max = 0;
  for (const host of hosts) {
    for (const point of readingsIn(host.readings, range)) {
      max = Math.max(max, point.rttUs / 1000);
    }
  }
  // Contrast comparable physical values rather than fitting each host separately.
  const step = max <= 100 ? 10 : max <= 1000 ? 100 : 1000;
  return Math.max(step, Math.ceil(max / step) * step);
}
