// Headless CPU replay of Web pressure at 60 and 120 Hz. No DOM or GPU
// work runs inside the clock. Use --check-recorded FILE without browsers.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {createHash} from "node:crypto";
import {readFileSync} from "node:fs";
import {createRequire} from "node:module";
import {cpus,release} from "node:os";
import {traces} from "../../evidence/performance/web-lift/settling/contacts.mjs";

const engines = ["chromium","firefox","webkit"];
const config = {rates:[60,120],passes:16,warmups:2,pairs:8};
const versions = {
  before:{revision:"fbc786f87",sha256:"77e8add9064a2c9db6ad452d6f4115bcfc8c0156cbad386939a694986e5dac18"},
  after:{revision:"cdc8700ec",sha256:"3b74a2dd0d4a370c70e3b998a173f59ef33959c7115d2ff765539196090711d5"},
};
const hash = data=>createHash("sha256").update(data).digest("hex");
const root = new URL("../../",import.meta.url);
const driver = readFileSync(new URL("evidence/performance/web-lift/settling/workload.mjs",root),"utf8")
  .replaceAll("\r\n","\n");
const inputs = JSON.stringify([...traces]);
const manifest = {config,versions,inputsSha256:hash(inputs),driverSha256:hash(driver)};

async function study({rates,passes,warmups,pairs}) {
  const [before,after,{run},cases] = await Promise.all([
    import("/before.mjs"),import("/after.mjs"),import("/workload.mjs"),
    fetch("/contacts.json").then(r=>r.json()),
  ]);
  const workloads = [], coverage = [];
  for (const hz of rates) {
    const totals = {hz,contacts:0,frames:0,values:0};
    for (const [name,series] of cases) {
      const kind = name.split(",")[0];
      const a = [], b = [];
      const result = run(before,kind,series,hz,a);
      run(after,kind,series,hz,b);
      if (a.length!==b.length || a.some((v,i)=>!Object.is(v,b[i])))
        throw new Error("Changed sequence, tick, lift or scheduling for "+name+" at "+hz+" Hz");
      for (const key of ["contacts","frames","values"]) totals[key] += result[key];
      workloads.push({kind,series,hz});
    }
    coverage.push(totals);
  }
  function sample(api) {
    let liftSum = 0, tickSum = 0, values = 0;
    const start = performance.now();
    for (let i=0;i<passes;i++) {
      for (const {kind,series,hz} of workloads) {
        const batch = run(api,kind,series,hz);
        liftSum += batch.liftSum;
        tickSum += batch.tickSum;
        values += batch.values;
      }
    }
    return {ms:performance.now()-start,liftSum,tickSum,values};
  }
  const rounds = [];
  for (let i=-warmups;i<pairs;i++) {
    const reverse = i%2!==0;
    const first = sample(reverse ? after : before);
    const second = sample(reverse ? before : after);
    for (const key of ["liftSum","tickSum","values"]) {
      if (!Number.isFinite(first[key]) || first[key]!==second[key])
        throw new Error("Mismatched timed workload for "+key);
    }
    if (i>=0) rounds.push({
      round:i+1,first:reverse ? "after" : "before",
      beforeMs:reverse ? second.ms : first.ms,afterMs:reverse ? first.ms : second.ms,
      liftSum:first.liftSum,tickSum:first.tickSum,values:first.values,
    });
  }
  return {coverage,rounds};
}

function summarize({coverage,rounds}) {
  assert.deepEqual(coverage.map(row=>row.hz),config.rates);
  let readings = 0;
  for (const {contacts,frames,values} of coverage) {
    assert.equal(contacts,688);
    assert(Number.isSafeInteger(frames) && frames>contacts);
    assert(Number.isSafeInteger(values) && values>frames && values<2*frames);
    readings += values;
  }
  assert.equal(rounds.length,config.pairs);
  for (const [i,p] of rounds.entries()) {
    assert.equal(p.round,i+1);
    assert.equal(p.first,i%2 ? "after" : "before");
    assert.equal(p.values,readings*config.passes);
    assert(Number.isFinite(p.liftSum) && p.liftSum>0 && Number.isSafeInteger(p.tickSum));
    assert.equal(p.liftSum,rounds[0].liftSum);
    assert.equal(p.tickSum,rounds[0].tickSum);
    for (const ms of [p.beforeMs,p.afterMs]) assert(Number.isFinite(ms) && ms>0);
  }
  function median(fn) {
    const sorted = rounds.map(fn).sort((a,b)=>a-b), n = sorted.length/2;
    return (sorted[n-1]+sorted[n])/2;
  }
  return {
    readingsPerPass:readings,
    medianBeforeMs:median(p=>p.beforeMs),
    medianAfterMs:median(p=>p.afterMs),
    medianPairedRatio:median(p=>p.beforeMs/p.afterMs),
    fasterPairs:rounds.filter(p=>p.afterMs<p.beforeMs).length,
  };
}

async function capture() {
  const playwright = await import("playwright");
  const files = {"/workload.mjs":driver,"/contacts.json":inputs};
  for (const [side,{revision,sha256}] of Object.entries(versions)) {
    const source = execFileSync("git",["show",revision+":ports/web/spring.mjs"],{cwd:root});
    assert.equal(hash(source),sha256);
    files["/"+side+".mjs"] = source;
  }
  const host = {
    utc:new Date().toISOString(),node:process.version,platform:process.platform,
    release:release(),arch:process.arch,cpu:cpus()[0].model,
    playwright:createRequire(import.meta.url)("playwright/package.json").version,
  };
  const results = {};
  for (const name of engines) {
    const browser = await playwright[name].launch({headless:true});
    try {
      const page = await browser.newPage();
      await page.route("http://fixture.test/**",route=>{
        const path = new URL(route.request().url()).pathname;
        if (path==="/") return route.fulfill({contentType:"text/html",body:"<!doctype html>"});
        if (!Object.hasOwn(files,path)) return route.abort();
        const contentType = path.endsWith(".json") ? "application/json" : "text/javascript";
        return route.fulfill({contentType,body:files[path]});
      });
      await page.goto("http://fixture.test/");
      const data = await page.evaluate(study,config);
      const summary = summarize(data);
      results[name] = {version:browser.version(),...data,summary};
      console.error(name,summary);
    } finally {
      await browser.close();
    }
  }
  return {manifest,host,results};
}

const args = process.argv.slice(2);
if (args.length===2 && args[0]==="--check-recorded") {
  const report = JSON.parse(readFileSync(args[1],"utf8"));
  assert.deepEqual(report.manifest,manifest);
  assert.deepEqual(Object.keys(report.results).sort(),engines);
  assert(report.host.node && report.host.playwright && report.host.cpu);
  for (const engine of engines) {
    const data = report.results[engine];
    assert(data.version);
    assert.deepEqual(summarize(data),data.summary);
    console.log(engine,data.version,data.summary);
  }
} else {
  assert(args.length===0 || (args.length===1 && args[0]==="--time"),
    "Expected --time or --check-recorded FILE");
  console.log(JSON.stringify(await capture(),null,2));
}
