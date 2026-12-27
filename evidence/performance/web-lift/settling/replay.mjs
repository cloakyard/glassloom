// Compare pressure and scheduling on identical XCTest clocks. Use the
// actual pre-change source from Git, with no generated bundle or browser.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {traces} from "./contacts.mjs";
import {run} from "./workload.mjs";
import * as current from "../../../../ports/web/spring.mjs";

const source = execFileSync("git",["show","fbc786f87:ports/web/spring.mjs"],{cwd:new URL("../../../../",import.meta.url)});
const prior = await import("data:text/javascript;base64,"+source.toString("base64"));
function replay(api,kind,series,hz) {
  const readings = [];
  let exp = 0, hypot = 0;
  const original = {exp:Math.exp,hypot:Math.hypot};
  Math.exp = x=>{ exp++; return original.exp(x); };
  Math.hypot = (...args)=>{ hypot++; return original.hypot(...args); };
  try {
    const {frames,contacts} = run(api,kind,series,hz,readings);
    return {readings,frames,contacts,hypot,exp};
  } finally {
    Object.assign(Math,original);
  }
}

console.log("kind,study,hz,sequences,contacts,frames,readings,hypot_before,hypot_after,exp_before,exp_after");
for (const hz of [60,120]) for (const [name,series] of traces) {
  const [kind] = name.split(",");
  const a = replay(prior,kind,series,hz), b = replay(current,kind,series,hz);
  assert.deepEqual(b.readings,a.readings);
  assert.equal(b.frames,a.frames);
  assert.equal(b.contacts,a.contacts);
  assert(b.hypot<a.hypot);
  if (kind==="button") assert(b.exp<a.exp);
  else assert.equal(b.exp,a.exp);
  console.log([name,hz,series.length,a.contacts,a.frames,a.readings.length/4,a.hypot,b.hypot,a.exp,b.exp].join(","));
}
