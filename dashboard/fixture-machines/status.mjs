export const OFFLINE_AFTER_MS = 90_000;
export const SKEW_WARNING_MS = 30_000;

export function hostStatus(host, nowMs) {
  if (host.received === null) return { kind: "unknown", text: "No data" };
  return nowMs - host.received >= OFFLINE_AFTER_MS
    ? { kind: "offline", text: "Offline" }
    : { kind: "online", text: "Recent reports" };
}

export function clockStatus(offset) {
  if (offset === null) {
    return { kind: "unknown", text: "Clock alignment unavailable" };
  }
  if (Math.abs(offset) < SKEW_WARNING_MS) {
    return { kind: "aligned", text: "Clock aligned" };
  }
  const direction = offset > 0 ? "ahead" : "behind";
  return { kind: "skewed", text: `Clock skew: ${duration(Math.abs(offset))} ${direction}` };
}

export function duration(ms) {
  const seconds = Math.floor(ms / 1000);
  if (seconds < 60) return `${seconds}s`;
  const minutes = Math.floor(seconds / 60);
  if (minutes < 60) return `${minutes}m ${seconds % 60}s`;
  return `${Math.floor(minutes / 60)}h ${minutes % 60}m`;
}
