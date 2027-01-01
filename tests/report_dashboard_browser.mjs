import assert from "node:assert/strict";
import { mkdir, writeFile } from "node:fs/promises";
import { join } from "node:path";
import { setTimeout as delay } from "node:timers/promises";
import { openBrowser } from "./dashboard_fixture_cdp.mjs";

const [executable, port, profile, destination] = process.argv.slice(2);
assert.match(port, /^[1-9]\d{0,4}$/);
assert(Number(port) <= 65535);
const browser = openBrowser(executable, profile);
try {
  const tab = await browser.tab();
  async function until(expression, label) {
    for (let i = 0; i < 70; i += 1) {
      try { if (await tab.evaluate(expression)) return; }
      catch (error) { if (!/context|Cannot find/i.test(String(error))) throw error; }
      await delay(100);
    }
    throw Error(`No ${label}: ${await tab.evaluate("document.body?.innerText")}`);
  }
  const cardCount = 'document.querySelectorAll(".card").length';
  async function viewport(width) {
    await tab.run("Emulation.setDeviceMetricsOverride", {width, height:900, deviceScaleFactor:1, mobile:false});
    await until(`innerWidth === ${width}`, "viewport");
  }
  async function capture(name) {
    if (!destination) return;
    await mkdir(destination,{recursive:true});
    const {data} = await tab.run("Page.captureScreenshot",{format:"png"});
    await writeFile(join(destination,`barometer-hub-${name}.png`),Buffer.from(data,"base64"));
  }
  await viewport(1280);
  const nav = await tab.run("Page.navigate",{url:`http://127.0.0.1:${port}/`});
  assert.equal(nav.errorText,undefined);
  await until(`${cardCount} === 2 && document.querySelector('#state').textContent.includes('2 of 2')`,"native hub history");
  const read = src => tab.evaluate(src);
  assert.match(await read("document.querySelector('#comparison').textContent"),
    /sample-weak reported weak Wi-Fi while sample-healthy reported healthy Wi-Fi/);
  assert.equal(await read("document.querySelectorAll('#timeline circle').length"),2);
  const scale = await read("document.querySelector('#timeline text').textContent");
  assert.equal(scale,"23.9 ms");
  const desktop = await read('[...document.querySelectorAll(".card")].map(c=>[c.offsetLeft,c.offsetTop])');
  assert(desktop[0][0] < desktop[1][0] && desktop[0][1] === desktop[1][1]);
  await capture("desktop");
  console.log("BM012 native Chrome PASS: separate received reports, Wi-Fi comparison, and shared latency scale");

  const key = {key:"Tab",code:"Tab",nativeVirtualKeyCode:9,windowsVirtualKeyCode:9};
  await read("document.querySelector('#refresh').focus()");
  await tab.run("Input.dispatchKeyEvent",{type:"rawKeyDown",...key});
  await tab.run("Input.dispatchKeyEvent",{type:"keyUp",...key});
  assert.equal(await read("document.activeElement.id"),"machine");
  await read(`(() => {
    const picker = document.querySelector("#machine");
    picker.value="sample-healthy"; picker.dispatchEvent(new Event("change",{bubbles:true}));
  })()`);
  assert.equal(await read(cardCount),1);
  assert.equal(await read("document.querySelector('.card h3').textContent"),"sample-healthy");
  assert.equal(await read("document.querySelector('#timeline text').textContent"),scale);
  assert.equal(await read("document.querySelectorAll('#timeline circle').length"),1);
  await read("document.querySelector('#refresh').click()");
  await until("!document.querySelector('#refresh').hasAttribute('aria-busy')","completed refresh");
  assert.equal(await read("document.activeElement.id"),"machine");
  assert.equal(await read("document.querySelector('#machine').value"),"sample-healthy");
  console.log("BM012 native Chrome PASS: machine selection and refresh preserve scale and keyboard focus");

  await read(`(() => {
    const picker = document.querySelector("#machine");
    picker.value=""; picker.dispatchEvent(new Event("change",{bubbles:true}));
  })()`);
  for (const width of [375,768,1920]) {
    await viewport(width);
    const layout = await read(`({
      boxes:[...document.querySelectorAll('.card')].map(c=>[c.offsetLeft,c.offsetTop]),
      fits:document.documentElement.scrollWidth<=innerWidth
    })`);
    assert(layout.fits,`${width}px overflowed`);
    if (width === 375) {
      assert(layout.boxes[0][1] < layout.boxes[1][1]);
      await capture("mobile");
    }
  }
  assert.deepEqual(tab.exceptions(),[]);
  console.log("BM012 native Chrome PASS: responsive widths 375/768/1280/1920 without overflow or exceptions");
} finally {
  browser.stop();
}
