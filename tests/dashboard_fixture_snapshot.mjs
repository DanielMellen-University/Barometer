import assert from "node:assert/strict";
import { test } from "node:test";
import { readSnapshot } from "../dashboard/fixture-machines/snapshot.mjs";

function example() {
  return {
    version: 1, fixture_now_ms: 4000, hosts: [
      {id: "sample-battlestation", last_received_ms: 3000, clock_offset_ms: null, readings: [[1, null, 4000]]},
      {id: "sample-ghost", last_received_ms: 3500, clock_offset_ms: -2000, readings: [[1, 3100, 0], [2, 3200, 8300]]},
    ],
  };
}

test("separates same-sequence readings, preserves zero and orders known displays", () => {
  const [ghost, battle] = readSnapshot(example()).hosts;
  assert.equal(ghost.label, "Ghost");
  assert.equal(ghost.readings[0].rttUs, 0);
  assert.deepEqual(battle.readings, [{seq: 1, atMs: null, rttUs: 4000}]);
});

test("rejects unexpected metadata, duplicate hosts and bogus timestamps", () => {
  for (const corrupt of [
    d => { d.hosts[0].debug = "host details"; },
    d => { d.hosts[0].id = d.hosts[1].id; },
    d => { d.hosts[0].readings[0][1] = 20; },
    d => { d.hosts[1].readings[1][1] = 3099; },
    d => { d.hosts[1].last_received_ms = 4001; },
    d => { d.hosts[1].readings[1][0] = 3; },
    d => { d.hosts[1].readings[1][2] = -1; },
    d => { d.hosts[1].readings = []; },
  ]) {
    const data = example();
    corrupt(data);
    assert.throws(() => readSnapshot(data), /Invalid fixture snapshot/);
  }
});
