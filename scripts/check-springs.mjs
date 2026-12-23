import {readFileSync} from "node:fs";
import assert from "node:assert/strict";
import {createLift,createSpring} from "../ports/web/spring.mjs";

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

// The press envelope is a Glassloom control behavior. A whole tap can
// fit between two frames, including on a high refresh rate display.
for (const hz of [30,60,90,120,144]) {
  const pulse = createLift(createSpring({duration:235,bounce:.24}));
  pulse.press(0);
  pulse.release(4);
  let peak = 0;
  for (let frame=1;frame<=hz/2;frame++) {
    peak = Math.max(peak,pulse.sample(frame*1000/hz).lift);
  }
  assert(peak > .6 && peak <= 1,"Missing or excessive tap lift at "+hz+" Hz");
  assert.deepEqual(pulse.sample(500),{lift:0,moving:false});
  pulse.press(600);
  pulse.release(604,true);
  assert(pulse.sample(680).lift < .1,"Cancelled contact replayed the tap pulse");
  pulse.press(700);
  pulse.release(820);
  const catchTime = 820+2000/hz;
  const before = pulse.sample(catchTime).lift;
  pulse.press(catchTime);
  assert(Math.abs(pulse.sample(catchTime).lift-before)<1e-9,"Re-grip jumped");
}

// At a higher bounce the returning spring crosses the visual floor.
// Pressing then should respond as promptly as pressing at rest.
const response = createSpring({duration:200,bounce:.45});
const catchLift = createLift(response);
catchLift.press(0);
catchLift.release(500);
assert(response.sample(1,0,0,100).value < 0);
assert.equal(catchLift.sample(600).lift,0);
catchLift.press(600);
assert(Math.abs(catchLift.sample(616).lift-response.sample(0,1,0,16).value)<1e-9);
