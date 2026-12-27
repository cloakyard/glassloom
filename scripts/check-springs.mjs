import "./check-springs-morph.mjs";
import {readFileSync} from "node:fs";
import assert from "node:assert/strict";
import {buttonLift,controlLift,createLift,createSpring} from "../ports/web/spring.mjs";

const rows = readFileSync(0,"utf8").trim().split("\n");
assert.equal(rows.length,5*4*124);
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

// Sampling a long hold must not change the velocity inherited at lift.
// Include a suspended display that skips the entire press.
const elastic = createSpring({duration:245,bounce:.9});
const held = elastic.sample(0,1,0,600);
const released = elastic.sample(held.value,0,held.velocity,32);
for (const hz of [30,60,90,120,144,0]) {
  for (const capped of [false,true]) {
    const pulse = createLift(elastic);
    pulse.press(0);
    for (let frame=1; hz && frame*1000/hz<600; frame++)
      assert(pulse.sample(frame*1000/hz,capped).moving,"Elastic hold stopped early at "+hz+" Hz");
    pulse.release(600);
    assert(Math.abs(pulse.sample(632,capped).lift-released.value)<1e-9);
    assert.deepEqual(pulse.sample(1000,capped),{lift:0,moving:false});
  }
}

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

// Skip both the lift and the first undershoot. A later positive lobe
// of the mathematical spring must not make the lens materialize again.
const landing = createSpring({duration:300,bounce:.7});
const quick = controlLift({duration:180,bounce:.2,minimumLift:95,releaseDuration:300,releaseBounce:.7});
quick.press(0);
quick.release(8);
const atRelease = createSpring({duration:180,bounce:.2}).sample(0,1,0,95);
const recoil = ms => landing.sample(atRelease.value,0,atRelease.velocity,ms);
assert(recoil(150).value < 0 && recoil(300).value > .05);
assert.deepEqual(quick.sample(395),{lift:0,moving:false});
quick.press(500);
quick.release(508);
const catching = recoil(40);
assert(Math.abs(quick.sample(635).lift-catching.value)<1e-9);
quick.press(635);
const resumed = createSpring({duration:180,bounce:.2}).sample(catching.value,1,catching.velocity,16);
assert(Math.abs(quick.sample(651).lift-resumed.value)<1e-9);
assert.throws(()=>controlLift({minimumLift:-1}),RangeError);
assert.throws(()=>controlLift({releaseBounce:1}),RangeError);

// A brief contact has no fixed dead time or forced growth. Keep the
// load and its slope through a fast release, catch and cancellation.
for (const cancelled of [false,true]) {
  const button = buttonLift();
  button.press(0);
  assert(button.sample(12).lift>0);
  function turn(ms,change) {
    const before = button.sample(ms-.001).lift;
    const at = button.sample(ms).lift;
    change();
    assert(Math.abs(button.sample(ms).lift-at)<1e-9,"Button jumped on a turn");
    const after = button.sample(ms+.001).lift;
    const incoming = (at-before)*1e6, outgoing = (after-at)*1e6;
    assert(Math.abs(incoming-outgoing)<.005,"Button dropped its incoming speed");
    return incoming;
  }
  assert(turn(137,()=>button.release(137,false,undefined,true))>12);
  assert(turn(139,()=>button.press(139))>12);
  assert(turn(143,()=>button.release(143,cancelled,undefined,true))>0);
  // The rising face now returns earlier. Check the whole arc so a
  // cancelled release cannot hide an undershoot between two samples.
  let low = 0;
  for (let ms=144;ms<=396;ms++) low = Math.min(low,button.sample(ms).lift);
  if (cancelled) assert.equal(low,0,"Cancellation started a new compression");
  else assert(low<-.08,"Release lost its compression");
  assert.deepEqual(button.sample(396),{lift:0,moving:false});
  button.press(1000);
  button.release(1050,false,undefined,true);
  assert(button.sample(1080).lift*16<1,"A single brief tap grew a full pulse");
}

// The third contact on Go in the light iPhone repeat catches a small
// residual. Skipping every frame until that contact must give the same
// face as following both earlier releases at display cadence.
{
  const sample = step => {
    const plate = buttonLift();
    for (const [down,up] of [[0,75.427],[76.636,125.360]]) {
      plate.press(down);
      for (let t=down+step;t<up;t+=step) plate.sample(t);
      plate.release(up,false,undefined,true);
      if (Number.isFinite(step)) plate.sample(up);
    }
    const start = 126.729;
    const h = plate.sample(start).lift;
    plate.press(start);
    assert.equal(plate.sample(start).lift,h);
    assert(h>0 && 16*h<1);
    const width = 16*plate.sample(179.489).lift;
    assert(Math.abs(width-6.333)<1.5,"Missed a rapid re-grip");
    plate.release(191.983,false,undefined,true);
    const rebound = plate.sample(215).lift;
    assert.deepEqual(plate.sample(700),{lift:0,moving:false});
    return [width,rebound];
  };
  const skipped = sample(Infinity);
  for (const hz of [60,90,120]) assert.deepEqual(sample(1000/hz),skipped);
}

// A new grip can catch a cancelled return just above rest. If it
// carries on below rest, the next release must not reveal a hidden dip.
for (const cancelled of [false,true]) {
  const button = buttonLift();
  button.press(0);
  button.release(150,true);
  button.press(215);
  assert(button.sample(215).lift>0);
  const before = button.sample(235).lift;
  assert(before<0);
  button.release(235,cancelled,undefined,true);
  assert.equal(button.sample(235).lift,before);
  assert.deepEqual(button.sample(700),{lift:0,moving:false});
}

// The faster return depends on speed at lift, independent of when
// the last frame was drawn. A long hold keeps the 380 ms return.
for (const held of [55,80,85,90,110,150,175,600]) {
  const q = (held/150)**6;
  const h = -Math.expm1(-q), v = 6000*q*Math.exp(-q)/held;
  const w = 2000*Math.PI/380;
  const excess = 80*Math.sqrt(h)*Math.max(0,v-4*w*h);
  const omega = w*(2-Math.exp(-excess*excess)) + 2*Math.sqrt(h)*v;
  const landing = createSpring({duration:2000*Math.PI/omega,bounce:.48});
  for (const frame of [0,1000/60,1000/120]) {
    const button = buttonLift();
    button.press(0);
    for (let t=frame;frame && t<held;t+=frame) button.sample(t);
    button.release(held,false,undefined,true);
    for (const t of [20,50,80,120]) {
      const expected = landing.sample(h,0,v,t).value;
      assert(Math.abs(button.sample(held+t).lift-expected)<1e-9,"Unexpected button return after "+held+" ms");
    }
    assert.deepEqual(button.sample(held+500),{lift:0,moving:false});
  }
}

// A touch thumb has a solid phase after the optical lift. Catching it
// there preserves the displayed size and velocity, including between frames.
const cap = createSpring({duration:235,bounce:.30});
const timeline = createLift(response);
timeline.press(0);
timeline.release(500,false,cap);
const compressed = cap.sample(1,0,0,160);
assert(compressed.value<-.04);
const before = timeline.sample(660).lift;
timeline.press(660);
assert.equal(timeline.sample(660).lift,before);
assert(Math.abs(timeline.sample(676).lift-response.sample(compressed.value,1,compressed.velocity,16).value)<.0001);
timeline.release(1200,false,cap);
assert(cap.sample(1,0,0,320).value>0);
assert.deepEqual(timeline.sample(1520),{lift:0,moving:false});

// A second finger-down can catch a compressed face. Cancelling the
// re-grip should finish that arc without adding a second rebound.
for (const bounce of [0,.48]) {
  const hand = createSpring({duration:450,bounce:.22});
  const fall = createSpring({duration:380,bounce:.48});
  const cancel = createSpring({duration:380,bounce});
  const pulse = createLift(hand,72,cancel);
  pulse.press(0);
  pulse.release(600,false,fall);
  pulse.press(810);
  const caught = pulse.sample(811).lift;
  assert(caught<-.14);
  pulse.release(811,true);
  assert.equal(pulse.sample(811).lift,caught);
  assert(pulse.sample(827).lift<0);
  assert.deepEqual(pulse.sample(1800),{lift:0,moving:false});
  const zero = cancel.firstZero(-.1,5);
  assert(zero>0 && Math.abs(cancel.sample(-.1,0,5,zero).value)<1e-10);
  if (!bounce) assert.equal(cancel.firstZero(-.1,-5),Infinity);
}
