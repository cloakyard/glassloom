// Isolated Node process. Use the package timeline and drive its actual callbacks.
import assert from "node:assert/strict";
import {createTimeline, createKeyframes, createPhases} from "../../ports/web/animation.mjs";

const origin = [112, 158, .34, .58];
const orbit = createKeyframes(origin, [
  {to: [352, 80, .50, .36], duration: 600},
  {to: [592, 158, .66, .58], duration: 600},
]);
const independent = createKeyframes([0], [
  {to: [1], duration: 300, curve: "linear"},
  {to: [1], duration: 450, curve: "hold"},
  {to: [-1], duration: 450},
]);
const labels = createPhases([450, 450, 300].map((duration, value) => ({duration, value})));
const zero = createPhases([0, 50, 0].map((duration, value) => ({duration, value})));
assert.deepEqual(zero.sample(0), {value: 1, progress: 0});
assert.deepEqual(zero.sample(50), {value: 2, progress: 1});

let now = 0, next, elapsed;
Object.defineProperty(globalThis, "performance", {value: {now: () => now}});
globalThis.matchMedia = () => ({matches: false, addEventListener() {}, removeEventListener() {}});
globalThis.cancelAnimationFrame = id => assert.equal(id, undefined);
globalThis.setTimeout = (fire, delay) => {
  assert.equal(next, undefined);
  return next = {fire, delay};
};
globalThis.clearTimeout = id => {
  if (id === next) next = undefined;
};
const ticks = [];
const clock = createTimeline({duration: 1200, interval: 50, render(frame) {
  elapsed = frame.elapsed;
  assert.equal(frame.finished, elapsed === 1200);
  assert.equal(frame.playing, !!next);
  ticks.push(elapsed);
}});
clock.play();
for (; now <= 1200; ++now) {
  if (now && now % 50 === 0) {
    assert.equal(next.delay, 50);
    next.fire();
  }
  assert.equal(clock.elapsed, now);
  const values = orbit.sample(now);
  const back = orbit.retarget(now, {to: origin, duration: 600});
  assert.deepEqual(back.sample(0), values);
  assert.deepEqual(back.sample(600), origin);
  const {value, progress} = labels.sample(now);
  console.log(...values, ...independent.sample(now), value, progress);
}
assert.deepEqual(ticks, Array.from({length: 25}, (_, i) => 50*i));
assert.equal(next, undefined);
clock.play();
now += 637;
next.fire();
assert.equal(next.delay, 13);
clock.pause();
now += 86400000;
assert.equal(clock.elapsed, 637);
assert.equal(next, undefined);
clock.play();
now += 551;
next.fire();
assert.equal(next.delay, 12);
now += 12;
next.fire();
assert.equal(elapsed, 1200);
assert.equal(next, undefined);
clock.play();
clock.setReduced(true);
assert.equal(elapsed, 1200);
clock.seek(600);
assert.equal(elapsed, 600);
clock.destroy();
assert.equal(next, undefined);
