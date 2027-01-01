import assert from "node:assert/strict";
import { mkdir, writeFile } from "node:fs/promises";
import { join } from "node:path";
import { setTimeout as delay } from "node:timers/promises";
import { openBrowser } from "./dashboard_fixture_cdp.mjs";

const [executable, port, profile, destination] = process.argv.slice(2);
assert.match(port, /^[1-9]\d{0,4}$/);
assert(Number(port) <= 65535);
const browser = openBrowser(executable, profile);
let assertions = 0;
const pass = label => { assertions += 1; console.log(`BM012 browser PASS: ${label}`); };

try {
  const tab = await browser.tab();
  const evaluate = source => tab.evaluate(source);
  async function until(expression, label) {
    for (let retry = 0; retry < 75; retry += 1) {
      try { if (await evaluate(expression)) return; } catch (error) {
        if (!/context|Cannot find/i.test(String(error))) throw error;
      }
      await delay(100);
    }
    throw new Error(`Browser did not show ${label}: ${await evaluate("document.body?.innerText")}`);
  }

  async function viewport(width, height = 900) {
    await tab.run("Emulation.setDeviceMetricsOverride", {width, height, deviceScaleFactor: 1, mobile: false});
    await until(`innerWidth === ${width}`, `${width}px viewport`);
  }

  async function screenshot(name) {
    if (!destination) return;
    await mkdir(destination, {recursive: true});
    const {data} = await tab.run("Page.captureScreenshot", {format: "png"});
    await writeFile(join(destination, `bm012-${name}.png`), Buffer.from(data, "base64"));
  }

  await viewport(1280);
  const navigation = await tab.run("Page.navigate", {url: `http://127.0.0.1:${port}/`});
  assert.equal(navigation.errorText, undefined, "browser could not reach the numeric loopback fixture");
  const status = 'document.querySelector("#snapshot-status")?.dataset.state';
  const cards = '[...document.querySelectorAll(".machine-card")]';
  const counts = `${cards}.length`;
  await until(`${status} === "current" && ${counts} === 2`, "current two-host dashboard");

  const details = await evaluate(`${cards}.map(card => ({
    label: card.querySelector("h2").textContent,
    health: card.querySelector(".badge").textContent,
    clock: card.querySelector(".clock-label").textContent,
    latency: card.querySelector('[data-metric="latency"] dd').textContent,
    scale: card.querySelector(".chart-scale").textContent,
    gap: card.querySelector("path").getAttribute("d").replace(/[^M]/g, "").length,
    x: card.getBoundingClientRect().x,
    y: card.getBoundingClientRect().y,
  }))`);
  assert.deepEqual(details.map(({label, health, clock, latency}) => [label, health, clock, latency]), [
    ["Ghost", "Recent reports", "Clock skew: 2m 3s ahead", "23 ms"],
    ["Battlestation", "Offline", "Clock aligned", "49 ms"],
  ]);
  pass("separate actual hub histories, offline age and independent clock skew");
  assert.equal(details[0].scale, details[1].scale);
  assert(details.every(item => item.gap === 2));
  pass("shared actual chart scale and real discontinuities");
  assert(details[0].x < details[1].x && details[0].y === details[1].y);
  pass("1280px real side-by-side layout");
  await screenshot("comparison");

  for (const width of [375, 768, 1920]) {
    await viewport(width);
    const layout = await evaluate(`({
      boxes: ${cards}.map(c => [c.getBoundingClientRect().x, c.getBoundingClientRect().y]),
      noOverflow: document.documentElement.scrollWidth <= innerWidth
    })`);
    assert(layout.noOverflow);
    if (width < 800) {
      assert.equal(layout.boxes[0][0], layout.boxes[1][0]);
      assert(layout.boxes[1][1] > layout.boxes[0][1]);
    } else {
      assert(layout.boxes[1][0] > layout.boxes[0][0]);
      assert.equal(layout.boxes[0][1], layout.boxes[1][1]);
    }
    pass(`${width}px layout without horizontal overflow`);
    if (width === 375) await screenshot("mobile");
  }

  const choose = (id, value) => evaluate(`(() => {
    const control = document.querySelector(${JSON.stringify(id)});
    control.focus();
    control.value = ${JSON.stringify(value)};
    control.dispatchEvent(new Event("change", {bubbles: true}));
  })()`);
  await choose("#machine-view", "sample-battlestation");
  assert.equal(await evaluate(counts), 1);
  assert.equal(await evaluate('document.querySelector(".machine-card h2").textContent'), "Battlestation");
  assert.equal(await evaluate('document.querySelector(".chart-scale").textContent'), details[1].scale);
  assert.equal(await evaluate('document.activeElement.id'), "machine-view");
  await choose("#time-window", "2");
  assert.equal(await evaluate('document.querySelector("path")'), null);
  assert.match(await evaluate('document.querySelector(".empty-timeline").textContent'), /No recorded readings/);
  assert.match(await evaluate('document.querySelector(".host-note").textContent'), /retained history/);
  pass("host and time selection keep stored status separate from empty window");
  await choose("#time-window", "8");
  await choose("#machine-view", "both");

  await tab.run("Page.bringToFront");
  await evaluate('document.querySelector("#refresh").focus()');
  const tabKey = {key: "Tab", code: "Tab", windowsVirtualKeyCode: 9, nativeVirtualKeyCode: 9};
  await tab.run("Input.dispatchKeyEvent", {type: "rawKeyDown", ...tabKey});
  await tab.run("Input.dispatchKeyEvent", {type: "keyUp", ...tabKey});
  assert.equal(await evaluate('document.activeElement.dataset.focus'), "sample-ghost");
  await evaluate(`window.disclosureKeypress = null;
    document.activeElement.addEventListener("keypress", event => {
      window.disclosureKeypress = [event.key, event.charCode, event.isTrusted];
    }, {once: true});`);
  // Blink's native summary activation needs the Enter character (keypress),
  // not just a raw keydown event with no text.
  const enter = {key: "Enter", code: "Enter", windowsVirtualKeyCode: 13, nativeVirtualKeyCode: 13};
  await tab.run("Input.dispatchKeyEvent", {type: "keyDown", ...enter, text: "\r", unmodifiedText: "\r"});
  await tab.run("Input.dispatchKeyEvent", {type: "keyUp", ...enter});
  assert.deepEqual(await evaluate("window.disclosureKeypress"), ["Enter", 13, true]);
  await until('document.querySelector(".machine-card details").open', "keyboard reading disclosure");
  assert.equal(await evaluate('document.querySelector(".machine-card tbody td:last-child").textContent'), "23 ms");
  pass("keyboard-operated disclosure shows the actual latest numeric reading");

  // A second click during the same pending request must not advance the fixture.
  await evaluate('document.querySelector("#refresh").click(); document.querySelector("#refresh").click()');
  await until(`${status} === "previous"`, "failed refresh retaining previous data");
  assert.equal(await evaluate(counts), 2);
  assert.match(await evaluate('document.querySelector("#snapshot-status").textContent'), /previous fixture snapshot/);
  pass("unavailable request retains historical panels without overlapping requests");

  await evaluate('document.querySelector("#refresh").click()');
  await until(`${status} === "current" && !document.querySelector(".machine-card [data-kind=skewed]")`, "recovered refresh");
  assert.equal(await evaluate('document.activeElement.dataset.focus'), "sample-ghost");
  assert.equal(await evaluate('document.querySelector(".machine-card details").open'), true);
  assert.equal(await evaluate('document.querySelectorAll(".badge[data-kind=online]").length'), 2);
  pass("successful refresh updates status without losing keyboard focus or disclosure");

  await evaluate('document.querySelector("#refresh").click()');
  await until(`${status} === "previous"`, "discarded earlier snapshot");
  assert.equal(await evaluate('document.querySelectorAll(".badge[data-kind=online]").length'), 2);
  pass("older snapshot does not replace current panel data");

  await evaluate('document.querySelector("#refresh").click()');
  await until(`${status} === "current" && document.querySelectorAll(".empty-timeline").length === 1`,
    "unaligned fixture separated from shared timeline");
  assert.match(await evaluate('document.querySelector(".empty-timeline").textContent'), /cannot place these readings/);
  assert.equal(await evaluate('document.querySelector("[data-machine=sample-battlestation] tbody td:nth-child(2)").textContent'), "Unaligned");
  pass("unknown alignment preserves RTT but never fabricates UTC");

  await evaluate('document.querySelector("#refresh").click()');
  await until(`${status} === "current" && document.querySelectorAll(".badge[data-kind=unknown]").length === 2`,
    "empty fixture");
  assert.equal(await evaluate('document.querySelectorAll(".reading-path, tbody").length'), 0);
  assert.equal(tab.exceptions().length, 0);
  pass("empty history shows no invented readings or browser exceptions");
  console.log(`BM012 real browser: ${assertions} checks passed (synthetic fixtures, no live hosts)`);
} finally {
  browser.stop();
}
