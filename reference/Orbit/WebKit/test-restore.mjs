// Preserve real errors before, during and after a WebGL call. A draw error
// must never press Retry, even if it has the same code as a setup error.
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";

const script = readFileSync(new URL("./restore.js",import.meta.url),"utf8");
const install = Function("window","trace","manual","innerWidth","innerHeight","document","console","MutationObserver",script);

class Context {
  canvas = new EventTarget();
  NO_ERROR = 0;
  statuses = [];
  getError() { return this.statuses.shift() ?? this.NO_ERROR; }
  linkProgram(code) { this.statuses.push(code); }
}

for (const [trace,existing,linked] of [[false,0,0x501],[true,0,0],[true,0x501,0],
                                       [true,0,0x501],[true,0x501,0x502]]) {
  const messages = [], record = {}, gl = new Context();
  const host = {orbitMemory:[{}],webkit:{messageHandlers:{contact:{postMessage:value=>messages.push(value)}}}};
  let clicked = 0, notify = ()=>{};
  const doc = {getElementById:()=>({hidden:false,click:()=>clicked++})};
  const log = {warn(){}};
  class Observer {
    constructor(callback) { notify = callback; }
    observe() {}
    disconnect() { notify = ()=>{}; }
  }
  install(host,trace,!trace,402,874,doc,log,Observer);
  host.orbitRestore(gl,record);
  assert.deepEqual(messages,[{resize:"loss"}]);
  gl.canvas.dispatchEvent(new Event("webglcontextlost"));
  if (existing) gl.statuses.push(existing);
  gl.canvas.dispatchEvent(new Event("webglcontextrestored"));
  gl.linkProgram(linked);
  for (const code of [existing,linked].filter(Boolean)) assert.equal(gl.getError(),code);
  assert.equal(gl.getError(),0);
  assert.equal(gl.getError,Context.prototype.getError);
  assert.equal(gl.linkProgram,Context.prototype.linkProgram);
  if (trace) {
    assert.deepEqual(record.restore.calls.slice(0,3).map(([key,,code])=>[key,code]),
      [["restored",existing],["before linkProgram",0],["linkProgram",linked]]);
  } else assert.equal(record.restore.calls,undefined);
  const report = (reason,code)=>{
    log.warn("Glassloom switched to an opaque surface",reason,Error("WebGL glass pass failed ("+code+")"));
    notify();
  };
  report("webgl-draw","0x501");
  report("webgl-pipeline","0x505");
  assert.equal(clicked,0);
  report("webgl-pipeline","0x501");
  report("webgl-pipeline","0x501");
  assert.equal(clicked,trace ? 0 : 1);
  if (trace) log.warn("Glassloom rebuilding restored WebGL pipeline","webgl-pipeline",
                      Error("WebGL pipeline setup failed (0x501)"));
  gl.linkProgram(0);
  assert.equal(record.restore.relinked,1);
  assert.equal(record.restore.attemptsBeforeLink,1);
}
