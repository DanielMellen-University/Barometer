import assert from "node:assert/strict";
import { test } from "node:test";
import { rangeFor, readingsIn, sharedScale } from "../dashboard/fixture-machines/timeline.mjs";

test("includes the left edge and snapshot time, excludes the right edge and unknown time", () => {
  const range = rangeFor(500000, 2);
  assert.deepEqual(range, {from: 380001, until: 500001});
  assert.deepEqual(readingsIn([380000, 380001, null, 500000, 500001]
    .map(atMs => ({atMs})), range).map(p => p.atMs), [380001, 500000]);
  assert.throws(() => rangeFor(500000, 600));
});

test("retains a single comparable scale even when a host is hidden", () => {
  const range = {from: 0, until: 100};
  const hosts = [
    {readings: [{atMs: 50, rttUs: 9000}, {atMs: 100, rttUs: 900000}]},
    {readings: [{atMs: 80, rttUs: 173000}, {atMs: null, rttUs: 999000}]},
  ];
  assert.equal(sharedScale(hosts, range), 200);
  assert.equal(sharedScale([], range), 10);
});
