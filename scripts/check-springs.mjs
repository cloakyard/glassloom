import {readFileSync} from "node:fs";
import assert from "node:assert/strict";
import {createSpring} from "../ports/web/spring.mjs";

const rows = readFileSync(0,"utf8").trim().split("\n");
assert.equal(rows.length,1984);
let position = 0, velocity = 0;
for (const row of rows) {
  const [period,bounce,from,to,v,t,x,speed] = row.trim().split(/\s+/).map(Number);
  const spring = createSpring({duration:period*1000,bounce});
  const point = spring.sample(from,to,v,t*1000);
  position = Math.max(position,Math.abs(point.value-x));
  velocity = Math.max(velocity,Math.abs(point.velocity-speed));
  assert(position < 1e-8 && velocity < 1e-7,row+" "+JSON.stringify(point));
}
console.log("Web vs SwiftUI",rows.length,"samples, max error",position,"pt,",velocity,"pt/s");
