'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const {test} = require('node:test');

// Evaluate the exact JavaScript the native loopback test fetched, with a
// hidden lightweight document so no browser dependencies or requests run.
const code = fs.readFileSync(process.argv[2], 'utf8');
const noop = () => {};
const context = vm.createContext({
  document: {hidden:true, getElementById: () => ({addEventListener:noop}), addEventListener:noop},
  clearTimeout:noop, URLSearchParams, TextDecoder
});
const api = vm.runInContext(code + '\n({readRecord, readTargets, readSeries, seriesPath, timelineWindow, ' +
  'recentWindow, recentLoss, healthFor, methodLabel, metricData, chartGeometry, chartDomain, ' +
  'readingText, decodeResponse, timeTicks})', context);
const plain = value => JSON.parse(JSON.stringify(value));
const base = {
  at_s:240, span_s:0, method:'tcp', samples:1, losses:0, latency_us:0,
  signal_dbm:null, quality_pct:null
};

test('reads redacted slots, never creates entries for arbitrary keys or duplicates', () => {
  const payload = {targets:[
    {target_id:1, kind:'router', latest:base},
    {target_id:1, kind:'endpoint'},
    {target_id:3, kind:'dns', latest:{...base, method:'tcp'}},
    {target_id:4, kind:'<img>', latest:base},
    {target_id:4, kind:'endpoint'}
  ]};
  const rows = api.readTargets(payload);
  assert.deepEqual(plain(rows.map(row => [row.id,row.kind])), [[1,'router'],[3,'dns']]);
  assert.equal(rows[0].latest.latency_us,0);
  assert.equal(rows[1].latest,null);
  assert.throws(() => api.readTargets({targets:{}}));
});

test('preserves measured zero and rejects impossible or missing projected data', () => {
  assert.equal(api.readRecord(base).latency_us,0);
  assert.equal(api.readRecord({...base, losses:1, latency_us:400}).latency_us,null);
  assert.equal(api.readRecord({...base, signal_dbm:200}).signal_dbm,null);
  assert.equal(api.readRecord({...base, quality_pct:-1}).quality_pct,null);
  for (const extra of [{span_s:50}, {samples:0}, {samples:1, losses:2},
    {at_s:Infinity}, {at_s:'240'}, {method:'unknown'}]) {
    assert.equal(api.readRecord({...base,...extra}),null);
  }
  assert.equal(api.readingText(0,'ms'),'0 ms');
  assert.equal(api.readingText(null,'dBm'),'No measured value');
});

test('bounds history, filters methods, sorts records, and honors exclusive window end', () => {
  const range = {from:120, until:300};
  const rows = [
    {...base, at_s:299}, {...base, at_s:120}, {...base, at_s:300},
    {...base, at_s:241, span_s:60}, {...base, at_s:125, method:'dns'},
    {...base, at_s:119}
  ];
  assert.deepEqual(plain(api.readSeries({rows},range,['tcp']).rows.map(row => row.at_s)),[120,299]);
  const many = api.readSeries({rows:Array(257).fill(base)},range,['tcp']);
  assert.equal(many.rows.length,256);
  assert.equal(many.truncated,true);
  assert.equal(api.readSeries({rows:[],truncated:true},range,['tcp']).truncated,true);
  assert.throws(() => api.readSeries({rows:null},range,['tcp']));
});

test('creates exact hour, day and week windows with numeric queries', () => {
  const time = 1000000;
  for (const [label,seconds] of [['hour',3600],['day',86400],['week',604800],['__proto__',3600]]) {
    assert.deepEqual(plain(api.timelineWindow(label,time)),{from:time+1-seconds,until:time+1});
  }
  const range = plain(api.timelineWindow('hour',10));
  assert.deepEqual(range,{from:0,until:11});
  assert.equal(api.seriesPath('/api/history',range,4),'/api/history?from=0&until=11&target=4');
  assert.equal(api.seriesPath('/api/wifi',range),'/api/wifi?from=0&until=11');
  assert.deepEqual(plain(api.recentWindow(10000,5000)),{from:8200,until:10001});
});

test('applies link health precedence, method thresholds and freshness honestly', () => {
  const good = {kind:'router',latest:base};
  const history = (samples, losses) => ({rows:[{samples,losses}], truncated:false});
  assert.equal(api.healthFor(good,250,10),'good');
  assert.equal(api.healthFor({...good,latest:{...base,latency_us:30000}},250,10),'slow');
  assert.equal(api.healthFor({...good,kind:'dns',latest:{...base,latency_us:249999}},250,10),'good');
  assert.equal(api.healthFor(good,250,10,history(20,1)),'lossy');
  assert.equal(api.healthFor(good,250,10,history(21,1)),'good');
  const loss = {...good,latest:{...base,losses:1,latency_us:null}};
  assert.equal(api.healthFor(loss,250,10,history(1,1)),'lossy');
  assert.equal(api.healthFor(loss,250,10,history(2,2)),'down');
  assert.equal(api.healthFor(loss,250,10,{...history(2,2),truncated:true}),'lossy');
  assert.equal(api.healthFor(good,301,10,history(2,2)),'unknown');
  assert.equal(api.healthFor(good,239,10),'unknown');
  assert.equal(api.recentLoss(history(0,0)),null);
});

test('derives latency, DNS, loss and Wi-Fi only from their respective values', () => {
  const rows = [{...base,latency_us:4250},{...base,at_s:250,samples:4,losses:1,signal_dbm:-54}];
  for (const [key, expected] of [
    ['latency',[4.25,0]],['dns',[4.25,0]],['loss',[0,25]],['wifi',[null,-54]]
  ]) {
    assert.deepEqual(plain(api.metricData({key},rows,15).map(point => point.value)),expected);
  }
  assert.deepEqual(plain(api.chartDomain({key:'loss'},[])),[0,100]);
});

test('same method and resolution are required for derived jitter and a connected line', () => {
  const rows = [
    base,{...base,at_s:250,latency_us:4200},{...base,at_s:260,latency_us:null},
    {...base,at_s:270,latency_us:2000},{...base,at_s:280,method:'icmp',latency_us:1200},
    {...base,at_s:290,method:'icmp',span_s:60,latency_us:1000},
    {...base,at_s:350,method:'icmp',span_s:60,latency_us:1700},
    {...base,at_s:900,method:'icmp',span_s:60,latency_us:2000}
  ];
  assert.deepEqual(plain(api.metricData({key:'jitter'},rows,10).map(point=>point.value)),[null,4.2,null,null,null,null,.7,null]);
  const points=api.metricData({key:'latency'},rows,10);
  const geometry=api.chartGeometry(points,{from:200,until:1000},[0,5],10);
  assert.equal((geometry.path.match(/L/g)||[]).length,2);
  assert.equal((geometry.path.match(/M/g)||[]).length,5);
  assert.equal(geometry.dots.length,7);
  assert(geometry.dots.flat().every(Number.isFinite));
  assert.equal(api.timeTicks({from:200,until:1000}).length,3);
});

test('method presentation does not invent why TCP was used', () => {
  assert.equal(api.methodLabel({method:'icmp'})[0],'ICMP');
  assert.equal(api.methodLabel({method:'tcp'})[0],'TCP');
  assert.match(api.methodLabel({method:'tcp', message:'wrong'})[1],/does not record the fallback reason/);
  assert.equal(api.methodLabel({method:'other'})[0],'Not recorded');
});

test('validates JSON type, framing and actual streaming size', async () => {
  const reply = body => new Response(body,{headers:{'Content-Type':'application/json'}});
  assert.deepEqual(plain(await api.decodeResponse(reply('{"readings":[0,1]}'))),{readings:[0,1]});
  const unicode = new TextEncoder().encode('{"status":"測定"}');
  const stream = new ReadableStream({start(controller) {
    controller.enqueue(unicode.slice(0,12)); controller.enqueue(unicode.slice(12)); controller.close();
  }});
  assert.equal((await api.decodeResponse(reply(stream))).status,'測定');
  await assert.rejects(api.decodeResponse(new Response('{}')),/unavailable/);
  await assert.rejects(api.decodeResponse(reply('{broken')),SyntaxError.name === 'SyntaxError' ? /JSON|property/i : /./);
  await assert.rejects(api.decodeResponse(reply('x'.repeat(128*1024+1))),/exceeds/);
  await assert.rejects(api.decodeResponse(new Response('{}',{headers:{
    'Content-Type':'application/json','Content-Length':'200000'}})),/unavailable/);
});
