// Check observable output separately from the generated source comparison.
// The checkpoints preserve the previous 0.3 touch calibration across edits.
import assert from "node:assert/strict";
import {menuCurves,menuTiming,sampleTiming} from "../ports/web/menu-motion.mjs";

const baseline = menuTiming();
assert.equal(baseline.duration,400);
assert.deepEqual(menuTiming({duration:320,bounce:.16}),baseline);
const custom = sampleTiming({duration:160,bounce:.22},60,-.25);
assert.equal(custom.duration,230);
assert.deepEqual(menuTiming(),baseline,"Custom timing must stay local");

const curves = {...menuCurves(),spring:baseline.easing,custom:custom.easing};
// Samples at 0, 40, 80, 130, 190, 250, 320 and 400 ms on the default clock.
// The custom launch uses the same relative offsets on a shorter clock.
const expected = {
  carry:  [0,.5192,1,1,1,1,1,1],
  lead:   [0,.1689,.5673,.8787,.995,1.0075,1.0026,1],
  widen:  [0,0,.2933,.7653,.9778,1.0077,1.003,1],
  unfurl: [0,0,0,.5252,.9527,1.0077,1,1],
  round:  [0,0,0,.13,.8136,.9979,1.0049,1],
  tip:    [0,1.0741,1.0026,.3304,.8071,.9945,1.0049,1],
  spring: [0,.1984,.5126,.8001,.9585,1.0028,1.007,1],
  custom: [0,.0127,.1637,.6004,.9293,1.0158,1.0139,1],
};
for (const [name,values] of Object.entries(expected)) {
  assert.match(curves[name],/^linear\(.+\)$/);
  const points = curves[name].slice(7,-1).split(",").map(Number);
  assert.equal(points.length,41,name);
  assert.ok(points.every(Number.isFinite),name);
  assert.deepEqual([0,4,8,13,19,25,32,40].map(i=>points[i]),values,name);
}
console.log("Menu timing matches 64 phase, overshoot and launch checkpoints");
