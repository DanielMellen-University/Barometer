import assert from "node:assert/strict";
import { test } from "node:test";
import { fetchSnapshot, MAX_SNAPSHOT_BYTES } from "../dashboard/fixture-machines/request.mjs";

const good = (body, headers = {}) => new Response(body, {
  headers: {"content-type": "application/json", ...headers},
});

test("uses only the fixture path and passes no credentials", async () => {
  const signal = new AbortController().signal;
  assert.deepEqual(await fetchSnapshot(signal, async (path, options) => {
    assert.equal(path, "/fixture/snapshot");
    assert.deepEqual(options, {signal, cache: "no-store", credentials: "omit", redirect: "error"});
    return good('{"ok":true}', {"content-length": "11"});
  }), {ok: true});
});

test("rejects non-JSON, mismatched framing, bad status and overlarge streams", async () => {
  for (const response of [
    new Response("{}"), good("{}", {"content-length": "3"}),
    good("{}", {"content-length": "99999"}),
    new Response("{}", {status: 503, headers: {"content-type": "application/json"}}),
    good("x".repeat(MAX_SNAPSHOT_BYTES + 1)),
  ]) {
    await assert.rejects(fetchSnapshot(undefined, async () => response), /snapshot/);
  }
});
