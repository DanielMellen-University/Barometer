import assert from "node:assert/strict";
import { test } from "node:test";
import { clockStatus, hostStatus } from "../dashboard/fixture-machines/status.mjs";

test("uses only receipt age with an inclusive offline boundary", () => {
  const host = {received: 1000, offset: 700000, readings: []};
  assert.equal(hostStatus(host, 90999).kind, "online");
  assert.equal(hostStatus(host, 91000).kind, "offline");
  assert.equal(hostStatus({...host, received: null}, 91000).kind, "unknown");
});

test("does not confuse unsigned offsets, unknown alignment and offline status", () => {
  assert.equal(clockStatus(null).kind, "unknown");
  assert.equal(clockStatus(29999).kind, "aligned");
  assert.equal(clockStatus(30000).text, "Clock skew: 30s ahead");
  assert.equal(clockStatus(-123000).text, "Clock skew: 2m 3s behind");
});
