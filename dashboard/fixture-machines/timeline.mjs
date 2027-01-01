export const WIDTH = 480;
export const HEIGHT = 144;
export const GAP_AFTER_MS = 30_000;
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

export function geometry(points, range, ceiling) {
  const inner = { left: 12, top: 9, width: WIDTH - 24, height: HEIGHT - 18 };
  let previous = null;
  const commands = [];
  const dots = [];
  for (const point of points) {
    const x = inner.left + inner.width * (point.atMs - range.from) / (range.until - range.from);
    const y = inner.top + inner.height * (1 - point.rttUs / 1000 / ceiling);
    const join = previous !== null && point.atMs - previous <= GAP_AFTER_MS;
    commands.push(`${join ? "L" : "M"}${x.toFixed(2)} ${y.toFixed(2)}`);
    dots.push([x.toFixed(2), y.toFixed(2)]);
    previous = point.atMs;
  }
  return { path: commands.join(" "), dots };
}
