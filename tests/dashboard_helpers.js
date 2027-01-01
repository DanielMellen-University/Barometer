'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const {test} = require('node:test');

// Evaluate the exact JavaScript the native loopback test fetched, with a
// hidden lightweight document so no browser dependencies or requests run.
const code = fs.readFileSync(process.argv[2], 'utf8');
const [origin, epoch, data] = process.argv.slice(3);
const requests = [];
const noop = () => {};
const context = vm.createContext({
  document: {hidden:true, getElementById: () => ({addEventListener:noop}), addEventListener:noop},
  clearTimeout:noop, URLSearchParams, TextDecoder, AbortController,
  fetch(path, options) {
    assert(/^http:\/\/127\.0\.0\.1:[1-9][0-9]*\/$/.test(origin));
    assert(/^\/api\/(?:history|wifi)\?/.test(path));
    requests.push(new URL(path, origin));
    return fetch(requests.at(-1), options);
  }
});
const api = vm.runInContext(code + '\n({readRecord, readTargets, readSeries, seriesPath, timelineWindow, ' +
  'recentWindow, recentLoss, healthFor, methodLabel, metricData, chartGeometry, chartDomain, ' +
  'readingText, decodeResponse, timeTicks, archiveSlices, tailStart, readTail, ' +
  'combineTimeline, compactTimeline, readTimeline, readDiagnoses, diagnosisWindow, diagnosisView, diagnosisPoller, rollWindow, rollPath, readRollups, rollFacts})', context);
const plain = value => JSON.parse(JSON.stringify(value));

if (origin === '--native-rollups') {
  const wire = JSON.parse(fs.readFileSync(0, 'utf8'));
  const report = api.readRollups(wire, {from:wire.from_s, until:wire.until_s});
  assert.equal(report.days.length, 3);
  assert.equal(report.weeks.length, 1);
  assert.equal(report.weeks[0].min_signal_dbm, -90);
  assert.equal(report.weeks[0].min_quality_pct, 0);
  assert.match(report.weeks[0].finding, /3 of 3 comparable days/);
  assert.deepEqual(plain(api.rollFacts(report.weeks[0], 'wifi'))[1], ['Weakest signal','-90 dBm']);
  console.log('served summary JS decoded the native day/week archive response');
  process.exit(0);
}

if (origin === '--native-diagnoses') {
  // Both inputs come from the real compiled loopback process. No
  // background polling or network access is needed in the JS context.
  const wire = JSON.parse(fs.readFileSync(0, 'utf8'));
  const span = {from:wire.from_s, until:wire.until_s};
  const result = api.readDiagnoses(wire, span);
  assert.equal(result.events.length, 2);
  assert.deepEqual(plain(result.events[0].affected), [{target_id:1, kind:'router'}]);
  assert.deepEqual(plain(result.events[1].affected), [
    {target_id:1, kind:'router'}, {target_id:2, kind:'endpoint'}
  ]);
  const view = api.diagnosisView(result, span);
  assert.deepEqual(plain(view.cards[0].targets), ['Router','Internet host 2']);
  assert.match(view.status, /2 observed events/);
  console.log('served diagnosis JS decoded the native redacted response');
  process.exit(0);
}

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

test('bounds historical windows by aligned, gap-free edges and keeps the tail inside the range', () => {
  const window = {from:93,until:7*86400+93};
  const slices = api.archiveSlices(window);
  assert.equal(slices.length,7);
  assert.equal(slices[0].from,93);
  assert.equal(slices.at(-1).until,window.until);
  assert(slices.every((part,i) => part.from < part.until && (i === 0 ||
    part.from === slices[i-1].until && part.from % 3600 === 0)));
  assert(api.tailStart(window,15) > window.until-960);
  assert(api.tailStart(window,15) < window.until);
  assert.deepEqual(plain(api.archiveSlices({from:0,until:0})),[]);
});

test('narrows a clipped tail toward the latest time and never reports it as verified when capped', async () => {
  let calls = 0;
  const signal=new AbortController().signal;
  const clipped = window => {
    calls++;
    return {rows:[{...base, at_s:window.from}], truncated:true};
  };
  const window={from:0,until:900};
  const unknown=await api.readTail(clipped,window,signal);
  assert.equal(calls,3);
  assert.equal(unknown.latestFrom,null);
  assert.equal(unknown.segments.at(-1).window.until,900);
  assert(unknown.segments.every((part,i,parts) => i===0 || parts[i-1].window.until===part.window.from));
  calls=0;
  const certain=await api.readTail(slice => ++calls < 2 ? {rows:[{...base,at_s:slice.from}],truncated:true} :
    {rows:[{...base,at_s:slice.until-1}],truncated:false},window,signal);
  assert.equal(calls,2);
  assert(certain.latestFrom>0);
  const combined=api.combineTimeline([],certain,window);
  assert.deepEqual(plain(combined.rows.map(row=>row.at_s)),[0,899]);
  assert.equal(combined.rows.at(-1).breakBefore,true);
  assert.equal(combined.partial,true);
});

test('compacts actual chart values without inventing readings or joining across gaps', () => {
  const series = Array.from({length:800},(_,i) => ({
    time:i, value:i===321?10000:i===401?null:i, span:0, method:'tcp'
  }));
  const compact=api.compactTimeline(series,1);
  assert(compact.length<=256);
  assert.equal(compact[0].time,0);
  assert.equal(compact.at(-1).time,799);
  assert(compact.some(point=>point.value===10000));
  assert.notEqual(compact.findLast(point=>point.time<401).segment,compact.find(point=>point.time>401).segment);
  assert(compact.every(point=>point.value===series[point.time].value));
});

test('native dense archive day/week queries reach old bands and verified new readings with bounded polling',
  {skip:!origin}, async () => {
    assert(/^http:\/\/127\.0\.0\.1:[1-9][0-9]*\/$/.test(origin));
    const now = Number(epoch);
    const readOptions = new AbortController().signal;
    for (const [range,seconds] of [['day',86400],['week',604800]]) {
      const cutoff=now+1-seconds;
      const raw = await fetch(new URL('/api/history?target=1&from='+cutoff+'&until='+(now+1),origin)).then(r=>r.json());
      assert.equal(raw.truncated,true);
      assert.equal(raw.rows.length,256);
      assert(raw.rows.at(-1).at_s<now-3600);
      const start = requests.length;
      const selection={range,reach:'1',dns:''};
      const snapshot=await api.readTimeline(now,false,selection,15,readOptions);
      const source=snapshot.series.reachability;
      assert(requests.length-start<=11);
      assert(source.partial && !source.error && source.latestFrom!==null);
      assert(source.rows.length>256);
      assert(source.rows[0].at_s<cutoff+seconds/6);
      assert(source.rows.some(row=>row.at_s>cutoff+seconds*.48&&row.at_s<cutoff+seconds*.65));
      assert.equal(source.rows.at(-1).latency_us,177000);
      const points=api.metricData({key:'latency'},source.rows,15);
      const compact=api.compactTimeline(points,15);
      assert(compact.length<=256);
      assert.equal(compact.at(-1).value,177);
      assert.equal(compact[0].time,points[0].time);
      const before=requests.length;
      const polled=await api.readTimeline(now+4,false,selection,15,readOptions);
      assert.equal(requests.length-before,1,'a visible poll should reuse the old archive');
      assert.equal(polled.series.reachability.rows.at(-1).latency_us,177000);
    }
    const at=now-1;
    const hour=Math.floor(at/3600)*3600;
    fs.appendFileSync(require('node:path').join(data,'raw-'+hour+'.tsv'),at+'\trouter\ttcp\t182000\t0\t-\t-\n');
    const next=await api.readTimeline(now+8,false,{range:'week',reach:'1',dns:''},15,readOptions);
    assert.equal(next.series.reachability.rows.at(-1).latency_us,182000);
    assert.equal(next.series.reachability.rows.at(-1).at_s,at);
  });

test('diagnosis contract validates exact windows, narrow enums and opaque slots', () => {
  const window = {from:40, until:50};
  const target = {target_id:1, kind:'router'};
  const coverage = {target, observations:2, first_observed_at_s:41, last_observed_at_s:44,
    complete:true, lag_count:1, confirmed_lag_starts_s:[41]};
  const event = {first_observed_at_s:41, last_observed_at_s:44, rounds:2, kind:'lag', cause:'router',
    affected:[target], message:'Slow responses were observed from two readings.'};
  const data = {from_s:40, until_s:50, coverage:[coverage], events:[event]};
  assert.deepEqual(plain(api.readDiagnoses(data, window).events), [event]);
  assert.deepEqual(plain(api.diagnosisWindow('600', 100)), {from:0,until:101});
  assert.deepEqual(plain(api.diagnosisWindow('120', 3800)), {from:201,until:3801});
  for (const bad of [
    {...data, until_s:51},
    {...data, coverage:[coverage, coverage]},
    {...data, coverage:[{...coverage, lag_count:0}]},
    {...data, coverage:[{...coverage, confirmed_lag_starts_s:[40]}]},
    {...data, events:[{...event, kind:'out-of-contract'}]},
    {...data, events:[{...event, affected:[{target_id:2,kind:'dns'}]}]},
    {...data, events:[{...event, last_observed_at_s:50}]},
    {...data, events:[event,event]},
    {...data, events:[{...event, affected:[target,target]}]}
  ]) assert.throws(() => api.readDiagnoses(bad, window), /Invalid diagnosis/);
  const leftCensored = {...coverage, complete:false, lag_count:null};
  assert.equal(api.readDiagnoses({...data, coverage:[leftCensored]}, window).coverage[0].lag_count, null);
});

test('diagnosis presentation labels only measured slots and distinguishes unknown from healthy', () => {
  const span = {from:1000,until:1100};
  const slots = [{target_id:2,kind:'endpoint'},{target_id:null,kind:'wifi'}];
  const observed = (number, affected = slots) => ({kind:'lag', message:'Measured ' + number, affected});
  const sparse = {target:slots[0], observations:1, complete:false, lag_count:null};
  const view = api.diagnosisView({events:Array.from({length:10}, (_, index) => observed(index)),coverage:[sparse]},span);
  assert.equal(view.cards.length,8);
  assert.equal(view.cards[0].message,'Measured 9');
  assert.deepEqual(plain(view.cards[0].targets),['Internet host 2','Wi-Fi']);
  assert.match(view.status,/latest 8 of 10/);
  assert.match(view.status,/incomplete evidence/);
  assert.match(api.diagnosisView({events:[],coverage:[{...sparse,observations:0}]},span).status,/No measured coverage/);
  assert.match(api.diagnosisView({events:[],coverage:[sparse]},span).status,/No anomalous observations/);
  assert.equal(api.diagnosisView({events:[observed(1,[])],coverage:[sparse]},span).cards[0].targets.length,0);
});

test('diagnosis polling cancels replaced and hidden requests without publishing stale data', async () => {
  let hidden = false, time = 0;
  const tasks = new Map(), calls = [], ready = [], failed = [], busy = [];
  const controller = api.diagnosisPoller({
    hidden:() => hidden,
    load:signal => new Promise(resolve => calls.push({signal, resolve})),
    ready:value => ready.push(value), unavailable:() => failed.push(true), busy:value => busy.push(value),
    delay:(fn,ms) => {tasks.set(++time,{fn,ms}); return time;}, cancel:id => tasks.delete(id)
  });
  const first = controller.refresh();
  await controller.refresh(true);
  assert.equal(calls.length,1);
  assert.equal(calls[0].signal.aborted,true);
  calls[0].resolve('stale');
  await first;
  assert.deepEqual(ready,[]);
  const next = [...tasks.values()].find(item => item.ms === 0);
  assert(next);
  const latest = next.fn();
  assert.equal(calls.length,2);
  calls[1].resolve('latest');
  await latest;
  assert.deepEqual(ready,['latest']);
  const third = controller.refresh();
  hidden = true;
  controller.visibility();
  assert.equal(calls[2].signal.aborted,true);
  calls[2].resolve('hidden');
  await third;
  assert.deepEqual(ready,['latest']);
  assert.deepEqual(failed,[]);
  assert.deepEqual(busy,[true,false,true,false,true,false]);
});

test('diagnosis polling reports the active request timeout and schedules independent retry', async () => {
  const timers = new Map(), calls = [], ready = [], failed = [];
  let time = 0;
  const controller = api.diagnosisPoller({
    hidden:() => false,
    load:signal => new Promise(resolve => calls.push({signal, resolve})),
    ready:value => ready.push(value), unavailable:() => failed.push(true), busy:noop,
    delay:(fn,ms) => {timers.set(++time,{fn,ms}); return time;}, cancel:id => timers.delete(id)
  });
  const request = controller.refresh();
  const deadline = [...timers.values()].find(item => item.ms === 12000);
  deadline.fn();
  assert.equal(calls[0].signal.aborted,true);
  calls[0].resolve('late');
  await request;
  assert.deepEqual(ready,[]);
  assert.deepEqual(failed,[true]);
  assert([...timers.values()].some(item => item.ms === 6000));
});

test('rollup request identifies the exact minute of a local clock change', () => {
  const win = api.rollWindow('7', 604855, at => at < 10200 ? -420 : -360);
  assert.deepEqual(plain(win), {from:0, until:604800, initial:-420, changes:[[10200,-360]]});
  assert.equal(api.rollPath(win,0), '/api/summaries?from=0&until=604800&target=0&offset=-420&changes=10200:-360');
  const half = api.rollWindow('14', 604860, () => 330);
  assert.equal(api.rollPath(half,4), '/api/summaries?from=0&until=604860&target=4&offset=330');
});
test('rollup decoder preserves known zero, null legacy extrema and observed lower bounds', () => {
  const window = {from:0,until:600};
  const zero = {day:0,coverage:'partial',observed_minutes:1,requested_minutes:10,samples:1,
    avg_latency_us:0,worst_latency_us:0,loss_pct:0,worst_loss_hour:{day:0,hour:0,attempts:1,lost:0},
    avg_signal_dbm:null,min_signal_dbm:null,max_signal_dbm:null,
    avg_quality_pct:null,min_quality_pct:null,max_quality_pct:null,
    lag_count:null,observed_lag_starts:1,finding:null};
  const payload = {from_s:0,until_s:600,days:[zero],weeks:[{...zero,day:-3}]};
  assert.equal(api.readRollups(payload,window).days[0].avg_latency_us,0);
  assert.equal(api.readRollups(payload,window).days[0].lag_count,null);
  for (const extra of [{coverage:'complete'}, {lag_count:0}, {avg_signal_dbm:-60,min_signal_dbm:-70},
    {worst_loss_hour:{day:1,hour:0,attempts:1,lost:0}}, {min_quality_pct:3,max_quality_pct:1}]) {
    assert.throws(() => api.readRollups({...payload,days:[{...zero,...extra}]},window));
  }
});

test('summary cards distinguish lower-bound lag, known zero and DNS timing', () => {
  const facts = plain(api.rollFacts({avg_latency_us:0,worst_latency_us:null,loss_pct:0,
    worst_loss_hour:null,lag_count:null,observed_lag_starts:2},'dns'));
  assert.deepEqual(facts, [['Mean DNS time','0 ms'],['Worst DNS time','Unknown'],
    ['Mean loss','0 %'],['Worst observed loss hour','Unknown'],['Lag starts','At least 2 observed']]);
});
