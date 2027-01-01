export const MAX_SNAPSHOT_BYTES = 24 * 1024;

export async function fetchSnapshot(signal, get = fetch) {
  const response = await get("/fixture/snapshot", {
    signal, cache: "no-store", credentials: "omit", redirect: "error",
  });
  const contentType = response.headers.get("content-type");
  const size = response.headers.get("content-length");
  if (!response.ok || !/^application\/json(?:\s*;.*)?$/i.test(contentType ?? "")
      || (size !== null && (!/^[1-9][0-9]*$/.test(size) || Number(size) > MAX_SNAPSHOT_BYTES))
      || !response.body) {
    await response.body?.cancel();
    throw new Error("Fixture snapshot unavailable");
  }
  const chunks = [];
  let bytes = 0;
  const reader = response.body.getReader();
  try {
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      bytes += value.byteLength;
      if (bytes > MAX_SNAPSHOT_BYTES) {
        await reader.cancel();
        throw new Error("Fixture snapshot exceeds the response bound");
      }
      chunks.push(value);
    }
  } finally {
    reader.releaseLock();
  }
  if (!bytes || (size !== null && Number(size) !== bytes)) throw new Error("Incomplete fixture snapshot");
  const combined = new Uint8Array(bytes);
  let start = 0;
  for (const chunk of chunks) {
    combined.set(chunk, start);
    start += chunk.byteLength;
  }
  return JSON.parse(new TextDecoder("utf-8", {fatal: true}).decode(combined));
}
