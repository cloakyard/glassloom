import assert from "node:assert/strict";
import {lensParameters} from "../ports/web/glass.mjs";
import {selectionMotion} from "../ports/web/selection-motion.mjs";
import {createLift,createSpring,dragSpeed,motionClock} from "../ports/web/spring.mjs";

// A moving thumb can continue painting long after its pressure has gone
// quiet. Reusing the visible value must not replace the analytical state.
for (const capped of [false,true]) {
  const response = createSpring({duration:245,bounce:.18});
  let samples = 0;
  const lift = createLift({...response,sample(...args) {
    samples++;
    return response.sample(...args);
  }});
  lift.press(0);
  const held = capped ? 180 : 500;
  assert.deepEqual(lift.sample(held,capped),{lift:1,moving:false});
  const before = samples;
  for (let i=1;i<=24;i++) assert.deepEqual(lift.sample(held+i,capped),{lift:1,moving:false});
  assert.equal(samples,before,"Tracking kept solving a settled lift");
  if (capped) assert(lift.sample(held+24).lift>1,"A capped read erased the overshoot");
  assert.equal(lift.sample(48,capped).lift,response.sample(0,1,0,48).value);
  const release = held+27;
  const peak = response.sample(0,1,0,release);
  lift.release(release);
  const returning = response.sample(peak.value,0,peak.velocity,24);
  assert.equal(lift.sample(release+24,capped).lift,returning.value);
  lift.press(release+24);
  const caught = response.sample(returning.value,1,returning.velocity,8);
  assert.equal(lift.sample(release+32,capped).lift,caught.value);
  lift.release(release+32,true);
  assert.deepEqual(lift.sample(release+500,capped),{lift:0,moving:false});
  lift.reset();
  assert.deepEqual(lift.sample(0,capped),{lift:0,moving:false});
}

// The minimum visible pulse may outlast the time to rest. Its pending
// release must wake even if the press already finished before the lift.
{
  const spring = createSpring({duration:20});
  const pulse = createLift(spring,100);
  const falling = start => {
    const p = spring.sample(0,1,0,start);
    return {lift:spring.sample(p.value,0,p.velocity,5).value,moving:true};
  };
  pulse.press(0);
  assert.deepEqual(pulse.sample(50,true),{lift:1,moving:false});
  pulse.release(55);
  assert.deepEqual(pulse.sample(70,true),{lift:spring.sample(0,1,0,70).value,moving:true});
  assert.deepEqual(pulse.sample(105,true),falling(100));
  pulse.reset();
  pulse.press(0);
  assert.deepEqual(pulse.sample(50,true),{lift:1,moving:false});
  pulse.release(55,true);
  assert.deepEqual(pulse.sample(60,true),falling(55));
}

// A bouncier press will dip back into view. Reuse only the current
// overshoot and continue scheduling through the first visible return.
{
  const spring = createSpring({duration:245,bounce:.65});
  let solves = 0;
  const pulse = createLift({...spring,sample(...args) {
    solves++;
    return spring.sample(...args);
  }});
  pulse.press(0);
  assert.deepEqual(pulse.sample(96,true),{lift:1,moving:true});
  const before = solves;
  for (const t of [105,130,190,207]) assert.deepEqual(pulse.sample(t,true),{lift:1,moving:true});
  assert.equal(solves,before,"A single overshoot was solved repeatedly");
  assert.equal(pulse.sample(207).lift,spring.sample(0,1,0,207).value);
  assert.equal(pulse.sample(216,true).lift,spring.sample(0,1,0,216).value);
  assert(pulse.sample(216,true).lift<1);
}

// A 600 px/s sweep followed by a 300 px/s reversal. Coalescing or
// splitting either leg must preserve the release velocity.
for (const hz of [30,60,90,120,144]) {
  let speed = 0;
  const dt = 1000/hz;
  for (const v of [600,-300])
    for (let i=0;i<hz/3;i++) speed = dragSpeed(speed,v/hz,dt,40);
  const retained = Math.exp(-1000/120);
  const expected = 600*(1-retained)*retained-300*(1-retained);
  assert(Math.abs(speed-expected)<1e-8,`drag changed direction differently at ${hz} Hz`);
}
assert.equal(dragSpeed(dragSpeed(0,10,0,40),-10,0,40),0);
assert.equal(dragSpeed(100,50,16,0),0);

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
  let selected = 0;
  const lens = selectionMotion(win,controller.signal,()=>selected,x=>{ face = x; },
    spring,(_,dt)=>{ elapsed += dt; });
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

  // Catch a returning thumb just before it reaches the floor. Its
  // velocity still points down, but optical pressure cannot be negative.
  {
    const caught = new AbortController();
    now = 0;
    i = 1;
    let lift;
    const thumb = selectionMotion(win,caught.signal,()=>0,(_,value)=>{
      lift = value;
      lensParameters({x:0,y:0,width:38,height:24,radius:12,role:"switch",lift});
    });
    thumb.press();
    until(158); thumb.release(false);
    until(332); thumb.press();
    frame(1000/3);
    assert.equal(lift,0);
    frame(350);
    assert(lift>0,"A re-grip at the floor must resume lifting");
    caught.abort();
  }

  // The default switch and picker stop at full lift. Releasing during
  // the hidden overshoot must still inherit the spring's exact velocity.
  if (hz) {
    const press = createSpring(spring);
    const held = new AbortController();
    now = 0;
    let lift;
    const still = selectionMotion(win,held.signal,()=>0,(_,v)=>{ lift=v; },spring);
    still.press();
    for (let tick=1; tick<=hz && callback; tick++) {
      frame(tick*1000/hz);
      assert.equal(lift,Math.min(1,press.sample(0,1,0,now).value));
      if (lift===1) assert(!callback,"Full lift kept repainting at "+hz+" Hz");
    }
    assert.equal(lift,1);
    now = 205;
    still.release(false);
    const peak = press.sample(0,1,0,now);
    frame(now+48);
    assert(Math.abs(lift-press.sample(peak.value,0,peak.velocity,48).value)<1e-9,
      "Sleeping at the crest discarded release momentum");
    held.abort();
  } else {
    // A late frame sees full lift just before a visible second lobe.
    // Keep sampling a more elastic custom press through that dip.
    const elastic = new AbortController();
    now = 0;
    let pressure;
    const bounce = selectionMotion(win,elastic.signal,()=>0,(_,v)=>{ pressure=v; },{...spring,bounce:.65});
    bounce.press();
    frame(115);
    assert.equal(pressure,1);
    assert(callback,"Visible rebound was cut off");
    frame(260);
    assert(pressure<.91,"Missed the second lobe");
    elastic.abort();
  }

  // A picker update precedes the new binding. Checkbox change arrives
  // afterwards. Either can reverse twice before a busy display repaints.
  for (const picker of [true,false]) {
    const controls = new AbortController();
    now = selected = 0;
    i = 1;
    let onTime = 0;
    const track = (on,dt)=>{ if (on) onTime += dt; };
    const motion = selectionMotion(win,controls.signal,()=>selected,x=>{ face = x; },
      spring,picker ? undefined : track);
    function update(next) {
      if (picker) motion.settle(selected,next);
      selected = next;
      if (!picker) motion.refresh();
    }
    const travel = createSpring(spring);
    let expected = travel.sample(0,1,0,38);
    expected = travel.sample(expected.value,0,expected.velocity,23);
    expected = travel.sample(expected.value,1,expected.velocity,39);
    update(1);
    until(38); update(0);
    until(61); update(1);
    frame(100);
    assert(Math.abs(face-expected.value)<1e-8,
      `${picker ? "picker" : "switch"} reversal at ${hz} Hz saw ${face} instead of ${expected.value}`);
    if (!picker) assert(Math.abs(onTime-77)<1e-8,"rail lost the time before a binding reversal");
    frame(1100);
    assert.equal(face,1);
    assert(!callback,"settled controls should sleep");
    if (picker) {
      update(0);
      frame(1140);
      update(-1);
      assert.equal(face,-1);
      assert(!callback,"clearing selection left a stale paint");
      update(2);
      assert.equal(motion.press(),2,"a new selection inherited the interrupted slide");
    }
    controls.abort();
  }

  // Half travel of a critically damped unit step is at
  // (1 + t) exp(-t) = 0.5. Only time beyond that point tints the rail.
  const hold = new AbortController();
  now = 0;
  i = 1;
  let active = 0;
  const toggle = selectionMotion(win,hold.signal,()=>0,()=>{},spring,(on,dt)=>{
    if (on) active += dt;
  });
  toggle.press();
  toggle.move(1);
  until(120);
  frame(120);
  assert(Math.abs(active-(120-1678.34699/drag.omega))<.25,
    `rail at ${hz} Hz used ${active} ms of tint after crossing the centre`);
  hold.abort();

  // The thumb can cross the midpoint twice between frames after a reversal.
  // Compare the time spent on the opposite side with the analytical path.
  for (const initial of [0,1]) {
    let opposite = 0;
    const contact = new AbortController();
    now = 0;
    i = 1;
    const motion = selectionMotion(win,contact.signal,()=>initial,x=>{ face=x; },spring,
      (on,dt)=>{ if (on!==initial) opposite += dt; });
    motion.press();
    motion.move(1-initial);
    until(46);
    motion.move(initial);
    until(110);
    frame(110);
    const turn = drag.sample(0,1,0,46);
    let expected = 0;
    for (let ms=.025;ms<64;ms+=.05)
      if (drag.sample(turn.value,0,turn.velocity,ms).value>=.5) expected+=.05;
    assert(Math.abs(opposite-expected)<.3,`Return tint lasted ${opposite} ms instead of ${expected} ms`);
    contact.abort();
  }

  // Deliver two earlier input samples together, after a quiet hold.
  // The face must reach the same point as it would on separate delivery.
  const batch = new AbortController();
  now = 0;
  const picker = selectionMotion(win,batch.signal,()=>0,x=>{ face=x; },spring);
  picker.press();
  frame(1000);
  assert(!callback);
  now = 1064;
  picker.move(1,1006);
  picker.move(.2,1048);
  frame(1064);
  assert(Math.abs(face-reverse.value)<1e-8,"Batched drag lost the first leg of the spring");
  batch.abort();

  // Let pressure go quiet before approaching the exact commit threshold.
  // The final face and rail must agree even when no more frames follow.
  for (const initial of [0,1]) {
    let tint;
    now = 0;
    const grip = new AbortController();
    const motion = selectionMotion(win,grip.signal,()=>initial,x=>{ face = x; },
      spring,on=>{ tint = on; });
    motion.press();
    frame(1000);
    motion.move(.5);
    while (callback && now<2000) frame(now+1000/(hz || 1));
    assert(!callback);
    assert.equal(face,.5);
    assert.equal(tint,1,"the settled tint disagrees with release at the exact centre");
    grip.abort();
  }
}

// Preference changes must not lose an active contact or resurrect a released one.
for (const pref of ["reduced-motion","forced-colors"]) {
  const controls = new AbortController();
  const media = new EventTarget();
  let now = 0, callback, lift;
  const win = {
    performance:{now:()=>now},
    matchMedia:query=>query.includes(pref) ? media : new EventTarget(),
    requestAnimationFrame(draw) { assert(!callback); callback = draw; return 1; },
    cancelAnimationFrame() { callback = undefined; },
  };
  const motion = selectionMotion(win,controls.signal,()=>0,(_,value)=>{ lift=value; });
  function preference(matches) {
    media.matches = matches;
    media.dispatchEvent(new Event("change"));
    if (matches) {
      assert.equal(lift,0,"a suspended display must clear lift without waiting for a frame");
      assert(!callback,pref+" left a pending selection frame");
    }
  }
  motion.press();
  preference(true);
  preference(false);
  assert(motion.needsFrame(),pref+" did not resume the held lift");
  const draw = callback;
  callback = undefined;
  draw(now+=500);
  assert(!callback);
  assert.equal(lift,1);
  motion.release(false);
  preference(true);
  preference(false);
  assert(!callback,pref+" restarted a released lift");
  assert.equal(lift,0);
  controls.abort();
}

// Time-stamped input can arrive after the paint it would have changed.
// A stale packet must never integrate backward or defer a fresh grip.
{
  let time = 82;
  const clock = motionClock({performance:{now:()=>time}});
  assert.equal(clock.input(10),10);
  assert.equal(clock.frame(58),58);
  assert.equal(clock.input(24),58);
  assert.equal(clock.input(1e12),82);
  assert.equal(clock.frame(75),82);
  time = 120;
  assert.equal(clock.input(NaN),120);
  time = 141;
  assert.equal(clock.input(),141);
  clock.reset();
  assert.equal(clock.input(64),64);
  assert.equal(clock.frame(40),64);
}
