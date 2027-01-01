import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import vm from "node:vm";

// Execute the production embedded script with a minimal DOM and serialized
// same-origin responses. This checks refresh behavior without a browser build.
const asset = await readFile(new URL("../src/report_hub_assets.blood", import.meta.url), "utf8");
const program = asset.split('priv const hub_js: str = r#"')[1].split('"#')[0];
class Element {
  constructor() {
    this.children = [];
    this.attributes = new Map();
    this.textContent = "";
    this.value = "";
    this.style = {setProperty() {}};
  }
  get options() { return this.children; }
  append(...children) { this.children.push(...children); }
  replaceChildren(...children) { this.children = children; }
  setAttribute(key, value) { this.attributes.set(key,value); }
  removeAttribute(key) { this.attributes.delete(key); }
  addEventListener() {}
}
function reading(signal, score, at = 199) {
  return {sequence:1,reporter_time_s:at,receipt_time_s:at,worst_rtt_us:null,checks:0,losses:0,
    signal_dbm:signal,driver_link_score:score};
}
function machine(id, wifi, signal, score, connection = "recent", at = 199) {
  return {id,connection,last_receipt_s:at,wifi,readings:[reading(signal,score,at)]};
}
const healthy = machine("sample-b","healthy",-51,10);
const weak = machine("sample-a","weak",-79,95);
const rolled = [
  machine("sample-a","stale",-79,95,"clock-unknown"), machine("sample-b","stale",-51,10,"clock-unknown"),
];
const responses = [
  {version:1,hub_time_s:200,machines:[weak,healthy]},
  {version:1,hub_time_s:195,machines:rolled},
  {version:1,hub_time_s:196,machines:[
    machine("sample-a","weak",-79,95,"recent",196), machine("sample-b","healthy",-51,10,"recent",196),
  ]},
  {version:1,hub_time_s:201,machines:[weak,machine("sample-b","unknown",null,10)]},
  {version:1,hub_time_s:202,machines:[weak,healthy]},
];
const elements = new Map(["machine","refresh","state","comparison","cards","timeline","range"]
  .map(key=>[key,new Element()]));
const context = vm.createContext({
  document:{
    hidden:false,getElementById:key=>elements.get(key),createElement:()=>new Element(),
    createElementNS:()=>new Element(),addEventListener(){},
  },
  Option:class {constructor(label,value) {this.textContent=label; this.value=value;}},
  fetch:async (path,options)=>{
    assert.equal(path,"/api/machines");
    assert.equal(options.cache,"no-store");
    const data=responses.shift();
    return {ok:Boolean(data),json:async ()=>data};
  },
  AbortController,setTimeout:()=>0,clearTimeout(){},setInterval(){},
});
const get = key => elements.get(key).textContent;
const cards = () => elements.get("cards").children.map(card=>card.children.map(node=>node.textContent).join(" "));
async function advance() { await vm.runInContext("update()",context); }
vm.runInContext(program,context);
await new Promise(setImmediate);
assert.match(get("comparison"),/sample-a reported weak Wi-Fi while sample-b reported healthy Wi-Fi/);
assert.match(cards()[1],/Driver link score 10/);
assert.doesNotMatch(cards()[1],/10%/);

await advance();
assert.match(get("state"),/Hub clock uncertain/);
assert.equal(get("comparison"),"");
assert.match(cards()[0],/Hub receipt age uncertain/);
assert.doesNotMatch(cards()[0],/Weak Wi-Fi|Healthy Wi-Fi/);

await advance();
assert.match(get("state"),/Hub clock uncertain/);
assert.equal(get("comparison"),"");
assert.match(cards()[0],/Radio reading freshness uncertain/);

await advance();
assert.match(get("state"),/2 of 2 machines sent measurements recently/);
assert.equal(get("comparison"),"");
assert.match(cards()[1],/No usable radio reading.*Driver link score 10/);

await advance();
assert.match(get("comparison"),/reported healthy Wi-Fi/);
assert.equal(responses.length,0);
console.log("BM012 production UI: serialized clock rollback, recovery, and score-only evidence passed.");
