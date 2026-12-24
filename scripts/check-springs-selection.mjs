import assert from "node:assert/strict";
import {selectionMotion} from "../ports/web/selection-motion.mjs";
import {createSpring} from "../ports/web/spring.mjs";

// One gesture, identical input timestamps. A delayed frame must not
// apply the final direction to the entire preceding interval.
const spring = {duration:245,bounce:.18,followDuration:185};
const drag = createSpring({duration:spring.followDuration});
const forward = drag.sample(0,1,0,42);
const reverse = drag.sample(forward.value,.2,forward.velocity,16);
const landed = createSpring(spring).sample(reverse.value,0,reverse.velocity,36);
for (const hz of [30,60,90,120,144,0]) {
  let now = 0, callback, face, elapsed = 0;
  const controller = new AbortController();
  const win = {
    performance:{now:()=>now},
    matchMedia:()=>new EventTarget(),
    requestAnimationFrame(draw) { assert(!callback); callback = draw; return 1; },
    cancelAnimationFrame() { callback = undefined; },
  };
  function frame(t) {
    now = t;
    const draw = callback;
    callback = undefined;
    draw(t);
  }
  const lens = selectionMotion(win,controller.signal,()=>0,(x,lift,moving,dt)=>{
    face = x;
    elapsed += dt;
  },spring);
  let i = 1;
  function until(t) {
    while (hz && i*1000/hz<t) frame(i++*1000/hz);
    now = t;
  }
  lens.press();
  until(6); lens.move(1);
  until(48); lens.move(.2);
  until(64); lens.release(false);
  frame(100);
  assert(Math.abs(face-landed.value)<1e-8, `display ${hz} Hz saw ${face} instead of ${landed.value}`);
  assert(Math.abs(elapsed-100)<1e-8, "contact sampling stole time from rail tint");
  assert.equal(lens.press(),face);
  frame(125);
  assert(Math.abs(face-landed.value)<1e-8, "re-grip drifted before the next move");
  now = 140; lens.move(1);
  frame(135); // RAF timestamp predates input delivery.
  frame(156);
  const caught = drag.sample(landed.value,1,0,16);
  assert(Math.abs(face-caught.value)<1e-8, "a late frame counted time twice");
  now = 160; lens.move(.1);
  now = 170; lens.release(true);
  now = 173;
  assert.equal(lens.press(),face,"an unpainted release shifted the next grip");
  controller.abort();
  assert(!callback);
}
