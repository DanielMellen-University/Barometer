import { spawn } from "node:child_process";

export function openBrowser(executable, profile) {
  const child = spawn(executable, [
    "--headless=new", "--remote-debugging-pipe", "--no-first-run", "--no-default-browser-check",
    "--disable-background-networking", "--disable-component-update", "--disable-sync",
    "--disable-extensions", "--no-proxy-server",
    // The wildcard applies to numeric destination literals too unless excluded.
    "--host-resolver-rules=EXCLUDE 127.0.0.1, MAP * ~NOTFOUND",
    "--disable-gpu", `--user-data-dir=${profile}`, "about:blank",
  ], {stdio: ["ignore", "ignore", "pipe", "pipe", "pipe"]});
  let serial = 0;
  let buffered = "";
  let errors = "";
  let failure;
  const pending = new Map();
  const events = [];
  child.stderr.setEncoding("utf8");
  child.stderr.on("data", chunk => { errors = (errors + chunk).slice(-8000); });

  function stopped(error) {
    failure = error;
    for (const request of pending.values()) {
      clearTimeout(request.timer);
      request.reject(error);
    }
    pending.clear();
  }
  child.on("error", stopped);
  child.stdio[3].on("error", stopped);
  child.stdio[4].on("error", stopped);
  child.on("exit", (code, signal) => stopped(new Error(`Browser exited: ${code ?? signal}\n${errors}`)));
  child.stdio[4].setEncoding("utf8");
  child.stdio[4].on("data", chunk => {
    buffered += chunk;
    let boundary;
    while ((boundary = buffered.indexOf("\0")) >= 0) {
      const frame = buffered.slice(0, boundary);
      buffered = buffered.slice(boundary + 1);
      if (!frame) continue;
      let packet;
      try { packet = JSON.parse(frame); } catch (error) {
        stopped(error);
        return;
      }
      if (!packet.id) {
        if (packet.method === "Runtime.exceptionThrown") events.push(packet);
        continue;
      }
      const request = pending.get(packet.id);
      if (!request) continue;
      pending.delete(packet.id);
      clearTimeout(request.timer);
      if (packet.error) request.reject(new Error(JSON.stringify(packet.error)));
      else request.resolve(packet.result);
    }
  });

  function command(method, params = {}, sessionId) {
    if (failure) return Promise.reject(failure);
    const id = ++serial;
    const packet = {id, method, params};
    if (sessionId) packet.sessionId = sessionId;
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => {
        pending.delete(id);
        reject(new Error(`Timed out: ${method}\n${errors}`));
      }, 8000);
      pending.set(id, {timer, resolve, reject});
      child.stdio[3].write(JSON.stringify(packet) + "\0");
    });
  }

  async function tab() {
    const {targetId} = await command("Target.createTarget", {url: "about:blank"});
    const {sessionId} = await command("Target.attachToTarget", {targetId, flatten: true});
    const run = (method, params) => command(method, params, sessionId);
    await run("Runtime.enable");
    await run("Page.enable");
    return {
      run,
      async evaluate(expression) {
        const result = await run("Runtime.evaluate", {expression, returnByValue: true, awaitPromise: true});
        if (result.exceptionDetails) {
          throw new Error(result.exceptionDetails.exception?.description ?? result.exceptionDetails.text);
        }
        return result.result.value;
      },
      exceptions: () => events.filter(packet => packet.sessionId === sessionId),
    };
  }

  return {tab, stop: () => child.kill()};
}
