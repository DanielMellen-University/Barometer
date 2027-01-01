export const MACHINES = Object.freeze({
  "sample-ghost": "Ghost", "sample-battlestation": "Battlestation",
});
const MAX_EPOCH = 4_102_444_800_000;
const MAX_RTT = 15_000_000;
const MAX_SAMPLES = 256;

function fields(object, names) {
  return object !== null && typeof object === "object" && !Array.isArray(object)
    && Object.keys(object).length === names.length
    && names.every(name => Object.hasOwn(object, name));
}

function within(value, min, max) {
  return Number.isSafeInteger(value) && value >= min && value <= max;
}

function fail() {
  throw new Error("Invalid fixture snapshot");
}

export function readSnapshot(data) {
  if (!fields(data, ["version", "fixture_now_ms", "hosts"])
      || data.version !== 1 || !within(data.fixture_now_ms, 0, MAX_EPOCH)
      || !Array.isArray(data.hosts) || data.hosts.length !== 2) fail();
  const byId = new Map();
  for (const host of data.hosts) {
    if (!fields(host, ["id", "last_received_ms", "clock_offset_ms", "readings"])
        || typeof host.id !== "string" || !Object.hasOwn(MACHINES, host.id) || byId.has(host.id)
        || !Array.isArray(host.readings) || host.readings.length > MAX_SAMPLES) fail();
    const received = host.last_received_ms;
    const offset = host.clock_offset_ms;
    if (received !== null && !within(received, 0, data.fixture_now_ms)) fail();
    if (offset !== null && (!within(offset, -86_400_000, 86_400_000) || received === null)) fail();
    if (Boolean(host.readings.length) !== (received !== null)) fail();
    let previous = 0;
    const readings = host.readings.map((row, i) => {
      if (!Array.isArray(row) || row.length !== 3 || row[0] !== i + 1
          || !within(row[2], 0, MAX_RTT)) fail();
      if (offset === null ? row[1] !== null : !within(row[1], previous, received)) fail();
      previous = row[1] ?? 0;
      return { seq: row[0], atMs: row[1], rttUs: row[2] };
    });
    byId.set(host.id, { id: host.id, label: MACHINES[host.id], received, offset, readings });
  }
  return { nowMs: data.fixture_now_ms, hosts: Object.keys(MACHINES).map(id => byId.get(id)) };
}
